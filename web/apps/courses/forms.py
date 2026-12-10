from django import forms

from apps.core.forms import BootstrapFormMixin

from .models import Course, Topic


class CourseForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Course
        fields = ("title", "description", "is_active")
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}


class TopicForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Topic
        fields = ("title", "order")
        help_texts = {"order": "Bo'sh yoki 0 qoldirilsa, ro'yxat oxiriga qo'shiladi."}

    def __init__(self, *args, course=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.course = course or getattr(self.instance, "course", None)
        self.fields["order"].required = False

    def clean_title(self):
        title = self.cleaned_data["title"].strip()
        qs = Topic.objects.filter(course=self.course, title__iexact=title)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("Bu kursda shunday nomli mavzu allaqachon bor.")
        return title

    def clean_order(self):
        return self.cleaned_data.get("order") or 0


class JoinCourseForm(BootstrapFormMixin, forms.Form):
    invite_code = forms.CharField(
        label="Taklif kodi",
        max_length=16,
        widget=forms.TextInput(attrs={"placeholder": "Masalan: AB7KX9QZ", "autofocus": True}),
    )

    def clean_invite_code(self):
        code = self.cleaned_data["invite_code"].strip().upper()
        try:
            self.course = Course.objects.get(invite_code=code)
        except Course.DoesNotExist as exc:
            raise forms.ValidationError("Bunday taklif kodli kurs topilmadi.") from exc
        if not self.course.is_active:
            raise forms.ValidationError("Bu kurs hozircha faol emas.")
        return code
