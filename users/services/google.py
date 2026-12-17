from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.db import IntegrityError, transaction

from google.auth.transport import requests
from google.oauth2 import id_token


User = get_user_model()


def verify_google_token(token):
    if not settings.GOOGLE_CLIENT_ID:
        raise ImproperlyConfigured(
            "GOOGLE_CLIENT_ID is not configured."
        )

    google_data = id_token.verify_oauth2_token(
        token,
        requests.Request(),
        settings.GOOGLE_CLIENT_ID,
    )

    if google_data.get("email_verified") is not True:
        raise ValueError("Google email is not verified.")

    if not google_data.get("sub") or not google_data.get("email"):
        raise ValueError("Required Google account data is missing.")

    return google_data


def get_or_create_google_user(google_data):
    google_sub = google_data["sub"]
    email = google_data["email"].strip().lower()

    user = User.objects.filter(google_sub=google_sub).first()

    if user is not None:
        if not user.is_active:
            raise ValueError("User account is inactive.")

        return user

    if not (
        email.endswith("@gmail.com")
        or google_data.get("hd")
    ):
        raise ValueError(
            "Additional email verification is required."
        )

    if User.objects.filter(email__iexact=email).exists():
        raise ValueError(
            "Use your existing sign-in method first."
        )

    full_name = google_data.get("name", "").strip()

    if not full_name or len(full_name) > User._meta.get_field("full_name").max_length:
        raise ValueError("Invalid Google account name.")

    try:
        with transaction.atomic():
            return User.objects.create_user(
                email=email,
                full_name=full_name,
                google_sub=google_sub,
                is_active=True,
                is_email_verified=True,
            )
    except IntegrityError as error:
        raise ValueError(
            "Unable to create Google account."
        ) from error
