from urllib.parse import urlencode

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.mail import send_mail

from users.tokens import generate_email_verification_token


def send_verification_email(user):
    if not settings.EMAIL_VERIFICATION_URL:
        raise ImproperlyConfigured(
            "EMAIL_VERIFICATION_URL is not configured."
        )

    token = generate_email_verification_token(user)

    query = urlencode({"token": token})

    verification_url = (
        f"{settings.EMAIL_VERIFICATION_URL}?{query}"
    )

    subject = "Підтвердження електронної пошти"

    message = (
        f"Вітаємо, {user.full_name}!\n\n"
        "Дякуємо за реєстрацію на платформі "
        "«Здійснювач мрій».\n\n"
        "Для підтвердження електронної пошти "
        "перейдіть за посиланням:\n"
        f"{verification_url}\n\n"
        "Посилання дійсне протягом 24 годин.\n\n"
        "Якщо ви не реєструвалися на нашій платформі, "
        "проігноруйте цей лист."
    )

    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )
