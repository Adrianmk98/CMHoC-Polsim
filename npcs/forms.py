from django import forms

from .models import NPCProfile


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


class NPCPersonaForm(AriaFormMixin, forms.ModelForm):
    """Party leader/deputy/executive-level editing: persona + kill switch only."""

    class Meta:
        model = NPCProfile
        fields = ['persona', 'is_active']
        widgets = {
            'persona': forms.Textarea(attrs={'class': 'form-control', 'rows': 10}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }


class NPCAdminForm(AriaFormMixin, forms.ModelForm):
    """Staff-level editing: all behavior-tuning fields."""

    class Meta:
        model = NPCProfile
        fields = ['persona', 'is_active', 'reply_chance', 'cooldown_minutes']
        widgets = {
            'persona': forms.Textarea(attrs={'class': 'form-control', 'rows': 10}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'reply_chance': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.05', 'min': 0, 'max': 1}),
            'cooldown_minutes': forms.NumberInput(attrs={'class': 'form-control', 'min': 0}),
        }
