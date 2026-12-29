from django import forms
from .models import Review, ReviewReport


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ("rating", "title", "comment")
        widgets = {
            "rating": forms.Select(
                choices=[(i, f"{i} ★") for i in range(5, 0, -1)],
                attrs={"class": "form-select"},
            ),
            "title": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "Short headline (optional)"}
            ),
            "comment": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Share your experience watching this movie...",
                }
            ),
        }


class ReviewReportForm(forms.ModelForm):
    class Meta:
        model = ReviewReport
        fields = ("reason", "details")
        widgets = {
            "reason": forms.Select(attrs={"class": "form-select form-select-sm"}),
            "details": forms.TextInput(
                attrs={"class": "form-control form-control-sm", "placeholder": "Optional details"}
            ),
        }
