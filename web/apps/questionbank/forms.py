from django import forms

from apps.core.forms import BootstrapFormMixin
from quizkit.models import Choice, Question, QuestionType

from .services import allowed_extensions


class QuestionForm(BootstrapFormMixin, forms.ModelForm):
    topic = forms.ModelChoiceField(
        label="Mavzu", queryset=None, required=False, empty_label="— mavzusiz —"
    )

    field_order = ("type", "text", "topic", "difficulty", "points", "explanation")

    class Meta:
        model = Question
        fields = ("type", "text", "difficulty", "points", "explanation")
        widgets = {
            "text": forms.Textarea(attrs={"rows": 3}),
            "explanation": forms.Textarea(attrs={"rows": 2}),
            "points": forms.NumberInput(attrs={"step": "0.5", "min": "0.01"}),
        }
        help_texts = {
            "explanation": "Natijalar sahifasida talabaga ko'rsatiladi (o'qituvchi ruxsat bersa).",
        }

    def __init__(self, *args, course, **kwargs):
        super().__init__(*args, **kwargs)
        self.course = course
        self.fields["topic"].queryset = course.topics.all()
        self.fields["topic"].widget.attrs["class"] = "form-select"
        if self.instance.pk and self.instance.topic_id:
            self.initial["topic"] = self.instance.topic_id

    def save(self, commit=True):
        self.instance.topic = self.cleaned_data.get("topic")
        self.instance.context = self.course
        return super().save(commit=commit)


class ChoiceForm(forms.ModelForm):
    class Meta:
        model = Choice
        fields = ("text", "is_correct")
        widgets = {
            "text": forms.TextInput(attrs={"class": "form-control", "placeholder": "Variant"}),
            "is_correct": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }
        labels = {"text": "Variant", "is_correct": "To'g'ri"}


class BaseChoiceFormSet(forms.BaseInlineFormSet):
    """Variantlar savol turiga mosligini ``Question.choice_errors()`` orqali tekshiradi.

    Bo'sh qoldirilgan qo'shimcha qatorlar e'tiborsiz qoldiriladi; qisqa javobli savolda har bir
    kiritilgan matn qabul qilinadigan to'g'ri javob hisoblanadi.
    """

    question_type: str | None = None

    def kept_forms(self):
        return [f for f in self.forms if f.cleaned_data and not f.cleaned_data.get("DELETE")]

    def clean(self):
        super().clean()
        if any(self.errors):
            return
        question_type = self.question_type or self.instance.type
        is_short = question_type == QuestionType.SHORT
        choices = [
            Choice(text=f.cleaned_data["text"], is_correct=is_short or f.cleaned_data["is_correct"])
            for f in self.kept_forms()
        ]
        errors = Question(type=question_type).choice_errors(choices)
        if errors:
            raise forms.ValidationError(errors)

    def save(self, commit=True):
        kept = self.kept_forms()
        is_short = self.instance.type == QuestionType.SHORT
        for form in self.forms:
            if form.instance.pk and form not in kept:
                form.instance.delete()
        for order, form in enumerate(kept, start=1):
            choice = form.instance
            choice.question = self.instance
            choice.order = order
            choice.is_correct = is_short or form.cleaned_data["is_correct"]
            choice.save()
        return [f.instance for f in kept]


MIN_CHOICE_ROWS = 4


def make_choice_formset(*, question, data=None):
    """Variantlar formseti: kamida 4 ta qator ko'rinadi."""
    existing = question.choices.count() if question.pk else 0
    formset_class = forms.inlineformset_factory(
        Question,
        Choice,
        form=ChoiceForm,
        formset=BaseChoiceFormSet,
        extra=max(MIN_CHOICE_ROWS - existing, 1),
        can_delete=True,
    )
    formset = formset_class(data=data, instance=question, prefix="choices")
    if data is not None:
        formset.question_type = data.get("type")
    return formset


class ImportForm(BootstrapFormMixin, forms.Form):
    file = forms.FileField(
        label="Fayl",
        help_text=(
            "Excel (.xlsx), CSV (.csv), Aiken (.txt) yoki Moodle GIFT (.gift, .txt). "
            "Hajmi 5 MB gacha."
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["file"].widget.attrs["accept"] = ",".join(f".{e}" for e in allowed_extensions())
