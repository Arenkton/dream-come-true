from django import forms

from dream.models import ReservationCancellationRequest


class CancellationReviewForm(forms.ModelForm):
    decision = forms.ChoiceField(
        label="Рішення адміністратора",
        choices=(
            ("", "Оберіть рішення"),
            (
                ReservationCancellationRequest.Status.APPROVED,
                "Схвалити звернення",
            ),
            (
                ReservationCancellationRequest.Status.REJECTED,
                "Відхилити звернення",
            ),
        ),
    )

    class Meta:
        model = ReservationCancellationRequest
        fields = (
            "decision",
            "admin_comment",
        )
        labels = {
            "admin_comment": "Коментар адміністратора",
        }
        widgets = {
            "admin_comment": forms.Textarea(
                attrs={
                    "rows": 5,
                    "cols": 70,
                }
            ),
        }

    def clean(self):
        cleaned_data = super().clean()

        decision = cleaned_data.get("decision")
        comment = cleaned_data.get("admin_comment", "").strip()

        if (
            decision
            == ReservationCancellationRequest.Status.REJECTED
            and not comment
        ):
            self.add_error(
                "admin_comment",
                "Вкажіть причину відхилення звернення.",
            )

        return cleaned_data
