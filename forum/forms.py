from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from .models import UserProfile

AVATAR_MAX_SIZE = 5 * 1024 * 1024


class AriaFormMixin:
    """Wires aria-describedby/aria-invalid so screen readers hear field errors."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            widget_id = field.widget.attrs.get('id', f'id_{name}')
            field.widget.attrs.setdefault('aria-describedby', f'{widget_id}-error')

    def full_clean(self):
        super().full_clean()
        for name, field in self.fields.items():
            if name in self.errors:
                field.widget.attrs['aria-invalid'] = 'true'


class ProfileEditForm(AriaFormMixin, forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ['avatar']
        widgets = {
            'avatar': forms.FileInput(attrs={'class': 'form-control', 'accept': 'image/*'}),
        }

    def clean_avatar(self):
        avatar = self.cleaned_data.get('avatar')
        if avatar and hasattr(avatar, 'size') and avatar.size > AVATAR_MAX_SIZE:
            raise forms.ValidationError('Image must be smaller than 5MB.')
        return avatar


class AccessibleAuthenticationForm(AriaFormMixin, AuthenticationForm):
    pass


class AccessibleUserCreationForm(AriaFormMixin, UserCreationForm):
    pass
