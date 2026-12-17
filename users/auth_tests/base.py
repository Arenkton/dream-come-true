from urllib.parse import parse_qs, urlsplit

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

User = get_user_model()
EMAIL = "olena@example.com"
PASSWORD = "Jasper!93Quill"
VERIFY = "https://frontend.example/verify-email/"
RESET = "https://frontend.example/reset-password"


@override_settings(
    EMAIL_VERIFICATION_URL=VERIFY,
    PASSWORD_RESET_URL=RESET,
    GOOGLE_CLIENT_ID="test-client",
    MAILERS={"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}},
    CACHES={"default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "auth-tests",
    }},
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
)
class AuthCase(APITestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)

    def account(self, **changes):
        fields = dict(email=EMAIL, full_name="Олена Коваль", password=PASSWORD,
                      is_active=True, is_email_verified=True)
        return User.objects.create_user(**{**fields, **changes})

    def post(self, name, data, status, **headers):
        response = self.client.post(
            reverse("users:" + name), data, format="json", **headers
        )
        self.assertEqual(response.status_code, status, name)
        return response

    def login(self, status=200, email=EMAIL, password=PASSWORD):
        return self.post("login", {"email": email, "password": password}, status)

    def register(self, status=201, omit=None, **changes):
        body = dict(email=EMAIL, fullName="Олена Коваль", password=PASSWORD,
                    confirmPassword=PASSWORD)
        body.update(changes)
        if omit:
            del body[omit]
        with self.captureOnCommitCallbacks(execute=True):
            return self.post("register", body, status)

    def link(self, base, *keys):
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [EMAIL])
        urls = [s for s in message.body.split() if s.startswith(base + "?")]
        self.assertEqual(len(urls), 1)
        params = parse_qs(urlsplit(urls[0]).query)
        self.assertEqual(set(params), set(keys))
        return {key: params[key][0] for key in keys}
