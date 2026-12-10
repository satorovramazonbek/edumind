from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from apps.core.forms import BootstrapFormMixin

from .models import Role, User


class RegisterForm(BootstrapFormMixin, UserCreationForm):
    # Administrator roli faqat admin panel orqali beriladi
    role = forms.ChoiceField(
        label="Rol",
        choices=[(Role.STUDENT, Role.STUDENT.label), (Role.TEACHER, Role.TEACHER.label)],
        initial=Role.STUDENT,
    )

    class Meta:
        model = User
        fields = ("full_name", "email", "role")

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Bu email bilan foydalanuvchi allaqachon mavjud.")
        return email


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    username = forms.EmailField(label="Email", widget=forms.EmailInput(attrs={"autofocus": True}))


class ProfileForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("full_name",)
