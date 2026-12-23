import re
import string

from django.core.exceptions import ValidationError
from django.utils import timezone


EMAIL_PATTERN = re.compile(
    r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+"
    r"(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*"
    r"@"
    r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
    r"[A-Za-z]{2,63}"
)


class PasswordPolicyValidator:
    def validate(self, password, user=None):
        errors = []

        if not 8 <= len(password) <= 128:
            errors.append(
                "Password must contain 8–128 characters."
            )

        if not re.search(r"[A-Z]", password):
            errors.append(
                "Password must contain an uppercase letter."
            )

        if not re.search(r"[a-z]", password):
            errors.append(
                "Password must contain a lowercase letter."
            )

        if not re.search(r"[0-9]", password):
            errors.append(
                "Password must contain a digit."
            )

        if not any(char in string.punctuation for char in password):
            errors.append(
                "Password must contain a special character."
            )

        if errors:
            raise ValidationError(errors)

    def get_help_text(self):
        return (
            "Password must contain 8–128 characters, "
            "an uppercase letter, a lowercase letter, "
            "a digit and a special character."
        )


def validate_person_name(value):
    separators = " -'’ʼ"

    if len(value.strip()) < 2:
        raise ValidationError(
            "Name must contain at least 2 characters."
        )

    if not any(
        char.isalpha() and char not in separators
        for char in value
    ):
        raise ValidationError(
            "Name must contain at least one letter."
        )

    if not all(
        char.isalpha() or char in separators
        for char in value
    ):
        raise ValidationError(
            "Name may contain only letters, spaces, "
            "hyphens and apostrophes."
        )

    return value


def validate_phone_number(value):
    if not re.fullmatch(r"\+[1-9][0-9]{7,14}", value):
        raise ValidationError(
            "Enter a valid phone number in international format."
        )


def validate_birth_date(value):
    if value > timezone.localdate():
        raise ValidationError(
            "Birth date cannot be in the future."
        )


def validate_image_size(value):
    max_size = 5 * 1024 * 1024

    if value.size > max_size:
        raise ValidationError(
            "Image size must not exceed 5 MB."
        )
