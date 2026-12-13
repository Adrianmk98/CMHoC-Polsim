from django import forms
from .models import RidingCandidacy, RidingNominationContest, RidingNominationCandidate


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


class RidingCandidacyForm(AriaFormMixin, forms.ModelForm):
    """Form for self-declaring candidacy in a riding's election"""

    class Meta:
        model = RidingCandidacy
        fields = ['statement']
        widgets = {
            'statement': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 6,
                'placeholder': 'Why are you running? (optional)'
            }),
        }
        labels = {
            'statement': 'Candidacy Statement'
        }


class RidingNominationContestForm(AriaFormMixin, forms.ModelForm):
    """Form for calling a riding nomination contest"""

    class Meta:
        model = RidingNominationContest
        fields = ['opens_at', 'closes_at']
        widgets = {
            'opens_at': forms.DateTimeInput(attrs={
                'class': 'form-control',
                'type': 'datetime-local'
            }),
            'closes_at': forms.DateTimeInput(attrs={
                'class': 'form-control',
                'type': 'datetime-local'
            }),
        }


class RidingNominationCandidateForm(AriaFormMixin, forms.ModelForm):
    """Form for self-nominating in a riding nomination contest"""

    class Meta:
        model = RidingNominationCandidate
        fields = ['platform']
        widgets = {
            'platform': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 8,
                'placeholder': 'Why should party members pick you to run in this riding?'
            }),
        }
        labels = {
            'platform': 'Campaign Platform'
        }
