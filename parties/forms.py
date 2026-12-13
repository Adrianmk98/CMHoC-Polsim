from django import forms
from .models import Party, LeadershipElection, ConfidenceVote, LeadershipCandidate, JoinRequest


PARTY_CONSTITUTION_PDF_MAX_SIZE = 20 * 1024 * 1024


class PartyForm(forms.ModelForm):
    """Form for creating a new party"""

    class Meta:
        model = Party
        fields = ['name', 'abbreviation', 'political_party', 'color', 'ideology', 'platform', 'constitution_pdf']
        widgets = {
            'name': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Full party name'
            }),
            'abbreviation': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Abbreviation (e.g., LPC, CPC)'
            }),
            'political_party': forms.Select(attrs={
                'class': 'form-select'
            }),
            'color': forms.TextInput(attrs={
                'class': 'form-control',
                'type': 'color',
            }),
            'ideology': forms.Select(attrs={
                'class': 'form-select'
            }),
            'platform': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 6,
                'placeholder': 'Describe your party\'s platform and policies...'
            }),
            'constitution_pdf': forms.FileInput(attrs={'class': 'form-control', 'accept': '.pdf'}),
        }

    def clean_constitution_pdf(self):
        pdf = self.cleaned_data.get('constitution_pdf')
        if pdf and hasattr(pdf, 'content_type'):
            if pdf.content_type != 'application/pdf':
                raise forms.ValidationError('File must be a PDF.')
            if pdf.size > PARTY_CONSTITUTION_PDF_MAX_SIZE:
                raise forms.ValidationError('PDF must be smaller than 20MB.')
        return pdf

    def clean_color(self):
        color = self.cleaned_data.get('color', '')
        if len(color) == 7 and color.startswith('#'):
            try:
                r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
            except ValueError:
                return color

            def linear(c):
                c = c / 255
                return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

            luminance = 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)
            contrast_with_white = (1.0 + 0.05) / (luminance + 0.05)
            if contrast_with_white < 4.5:
                raise forms.ValidationError(
                    'This color is too light to read as white text on the party badge. '
                    'Please pick a darker shade.'
                )
        return color


class LeadershipElectionForm(forms.ModelForm):
    """Form for creating a leadership election"""
    
    class Meta:
        model = LeadershipElection
        fields = ['title', 'description', 'closes_at']
        widgets = {
            'title': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Election title'
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Description of this leadership election...'
            }),
            'closes_at': forms.DateTimeInput(attrs={
                'class': 'form-control',
                'type': 'datetime-local'
            }),
        }


class LeadershipCandidateForm(forms.ModelForm):
    """Form for nominating yourself for leadership"""
    
    class Meta:
        model = LeadershipCandidate
        fields = ['platform']
        widgets = {
            'platform': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 8,
                'placeholder': 'Why should party members vote for you? What is your vision for the party?'
            }),
        }
        labels = {
            'platform': 'Campaign Platform'
        }


class ConfidenceVoteForm(forms.ModelForm):
    """Form for initiating a confidence vote"""
    
    class Meta:
        model = ConfidenceVote
        fields = ['reason']
        widgets = {
            'reason': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 6,
                'placeholder': 'Explain why you are calling for a vote of no confidence...'
            }),
        }
        labels = {
            'reason': 'Reason for No Confidence Vote'
        }


class JoinRequestForm(forms.ModelForm):
    """Form for requesting to join a party"""
    
    class Meta:
        model = JoinRequest
        fields = ['message']
        widgets = {
            'message': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Why do you want to join this party? (optional)'
            }),
        }
        labels = {
            'message': 'Application Message'
        }