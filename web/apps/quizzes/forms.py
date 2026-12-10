from django import forms

from apps.core.forms import BootstrapFormMixin
from quizkit.models import Difficulty, Quiz, QuizRule

DATETIME_FORMAT = "%Y-%m-%dT%H:%M"


class DateTimeLocalInput(forms.DateTimeInput):
    input_type = "datetime-local"

    def __init__(self, **kwargs):
        super().__init__(format=DATETIME_FORMAT, **kwargs)


class QuizForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Quiz
        fields = (
            "title",
            "description",
            "selection_mode",
            "scoring",
            "time_limit_min",
            "max_attempts",
            "opens_at",
            "closes_at",
            "shuffle",
            "shuffle_choices",
            "show_explanations",
        )
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "opens_at": DateTimeLocalInput(),
            "closes_at": DateTimeLocalInput(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("opens_at", "closes_at"):
            self.fields[name].input_formats = [DATETIME_FORMAT]
        self.fields["time_limit_min"].widget.attrs["min"] = 1
        if self.instance.pk and self.instance.attempts.exists():
            # Urinishlar boshlangandan keyin tanlash usulini o'zgartirish natijalarni buzadi
            self.fields["selection_mode"].disabled = True


class QuizRuleForm(BootstrapFormMixin, forms.ModelForm):
    topic = forms.ModelChoiceField(
        label="Mavzu", queryset=None, required=False, empty_label="Istalgan mavzu"
    )

    field_order = ("topic", "difficulty", "count")

    class Meta:
        model = QuizRule
        fields = ("difficulty", "count")  # topic — GenericForeignKey, yuqorida alohida
        labels = {"count": "Soni"}

    def __init__(self, *args, course, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["topic"].queryset = course.topics.all()
        self.fields["difficulty"].choices = [("", "Istalgan qiyinlik"), *Difficulty.choices]
        self.fields["count"].widget.attrs["min"] = 1

    def save(self, commit=True):
        self.instance.topic = self.cleaned_data.get("topic")
        return super().save(commit=commit)


class QuestionFilterForm(BootstrapFormMixin, forms.Form):
    q = forms.CharField(label="Qidiruv", required=False)
    topic = forms.ModelChoiceField(
        label="Mavzu", queryset=None, required=False, empty_label="Barcha mavzular"
    )
    difficulty = forms.ChoiceField(
        label="Qiyinlik", required=False, choices=[("", "Barcha"), *Difficulty.choices]
    )

    def __init__(self, *args, course, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["topic"].queryset = course.topics.all()

    def filter(self, qs):
        if not self.is_valid():
            return qs
        data = self.cleaned_data
        if data.get("q"):
            qs = qs.filter(text__icontains=data["q"])
        if data.get("topic"):
            qs = qs.for_topic(data["topic"])
        if data.get("difficulty"):
            qs = qs.filter(difficulty=data["difficulty"])
        return qs
