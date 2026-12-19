import re

from django import forms
from django.core.exceptions import ValidationError

from .models import SMSMessage
from .strategies import get_default_provider_key

MAX_SMS_BODY_LENGTH = 1600
PHONE_SEPARATOR_RE = re.compile(r"[\s\-().]+")


def normalize_and_validate_phone(raw_value: str) -> str:
    value = (raw_value or "").strip()
    if not value:
        raise ValidationError("Please enter a recipient phone number.")

    normalized = PHONE_SEPARATOR_RE.sub("", value)

    if not normalized.startswith("+"):
        raise ValidationError(
            "Include the country code starting with '+' (for example, +639171234567)."
        )

    digits = normalized[1:]
    if not digits or not digits.isdigit():
        raise ValidationError(
            "Phone number must contain only digits after '+' (for example, +639171234567)."
        )

    if digits.startswith("0"):
        raise ValidationError(
            "Country code after '+' cannot start with 0 (for example, +639171234567)."
        )

    if len(digits) < 8 or len(digits) > 15:
        raise ValidationError(
            "Enter a valid international phone number with 8 to 15 digits after '+'."
        )

    if len(normalized) > 20:
        raise ValidationError("Phone number cannot exceed 20 characters.")

    return normalized


def validate_sms_body(raw_value: str) -> str:
    cleaned = (raw_value or "").strip()
    if not cleaned:
        raise ValidationError("Please enter a message before sending.")

    if len(cleaned) > MAX_SMS_BODY_LENGTH:
        raise ValidationError(
            f"Message is too long ({len(cleaned)} characters). "
            f"Please keep it within {MAX_SMS_BODY_LENGTH:,} characters."
        )

    return cleaned


class SMSForm(forms.ModelForm):
    provider = forms.ChoiceField(
        label="SMS Provider (Strategy)",
        choices=SMSMessage.Provider.choices,
        required=False,
        help_text=(
            "Strategy Pattern: switch between Sandbox Simulator (local demo) "
            "and Twilio Gateway (live API) at runtime."
        ),
        widget=forms.Select(
            attrs={
                "id": "id_provider",
                "class": "form-input form-select",
                "aria-describedby": "provider-help",
            }
        ),
    )

    recipient = forms.CharField(
        label="Recipient Phone Number",
        max_length=20,
        required=True,
        help_text="Use international E.164 format with country code (e.g., +639171234567).",
        error_messages={
            "required": "Please enter a recipient phone number.",
            "max_length": "Phone number cannot exceed 20 characters.",
        },
        widget=forms.TextInput(
            attrs={
                "id": "id_recipient",
                "class": "form-input",
                "type": "tel",
                "inputmode": "tel",
                "autocomplete": "tel",
                "placeholder": "+639171234567",
                "maxlength": "20",
                "aria-describedby": "recipient-help",
            }
        ),
    )

    body = forms.CharField(
        label="Message",
        required=True,
        help_text="Standard SMS segments are 160 characters (up to 1,600 characters max).",
        error_messages={
            "required": "Please enter a message before sending.",
        },
        widget=forms.Textarea(
            attrs={
                "id": "id_body",
                "class": "form-textarea",
                "rows": 5,
                "placeholder": "Write your SMS message here...",
                "maxlength": str(MAX_SMS_BODY_LENGTH),
                "aria-describedby": "body-help body-counter",
            }
        ),
    )

    class Meta:
        model = SMSMessage
        fields = ["provider", "recipient", "body"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound and not self.initial.get("provider"):
            self.fields["provider"].initial = get_default_provider_key()

    def full_clean(self):
        super().full_clean()
        if self.is_bound and self._errors:
            for field_name in self._errors:
                if field_name in self.fields:
                    widget = self.fields[field_name].widget
                    existing_classes = widget.attrs.get("class", "")
                    if "is-invalid" not in existing_classes.split():
                        widget.attrs["class"] = f"{existing_classes} is-invalid".strip()
                    widget.attrs["aria-invalid"] = "true"

    def clean_provider(self):
        selected = (self.cleaned_data.get("provider") or "").strip().lower()
        return selected or get_default_provider_key()

    def clean_recipient(self):
        return normalize_and_validate_phone(self.cleaned_data.get("recipient", ""))

    def clean_body(self):
        return validate_sms_body(self.cleaned_data.get("body", ""))
