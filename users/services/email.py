from urllib.parse import urlencode

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.mail import send_mail
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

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


def send_password_reset_email(user):
    if not settings.PASSWORD_RESET_URL:
        raise ImproperlyConfigured(
            "PASSWORD_RESET_URL is not configured."
        )

    token = default_token_generator.make_token(user)
    uid = urlsafe_base64_encode(force_bytes(user.pk))

    query = urlencode({
        "uid": uid,
        "token": token,
    })

    reset_url = f"{settings.PASSWORD_RESET_URL}?{query}"

    subject = "Відновлення пароля"

    message = (
        f"Вітаємо, {user.full_name}!\n\n"
        "Ми отримали запит на відновлення пароля "
        "вашого облікового запису на платформі "
        "«Здійснювач мрій».\n\n"
        "Для встановлення нового пароля "
        "перейдіть за посиланням:\n"
        f"{reset_url}\n\n"
        "Посилання дійсне протягом 1 години.\n\n"
        "Якщо ви не надсилали цей запит, "
        "проігноруйте цей лист."
    )

    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )
