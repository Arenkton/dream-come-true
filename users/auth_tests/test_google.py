from time import time
from unittest.mock import ANY, patch

from django.urls import reverse
from google.auth.exceptions import TransportError
from rest_framework.test import APIClient
from django.conf import settings

from .base import AuthCase, User


class GoogleTests(AuthCase):
    def setUp(self):
        super().setUp()
        self.client = APIClient(enforce_csrf_checks=True)
        self.verify = self.enterContext(
            patch("users.services.google.id_token.verify_oauth2_token")
        )
        self.challenge()

    def challenge(self):
        response = self.client.get(reverse("users:google-challenge"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        data = response.json()
        self.csrf = data["csrfToken"]
        self.verify.return_value = {
            "nonce": data["nonce"],
            "sub": "google-user-001",
            "email": "Olena@Gmail.com",
            "email_verified": True,
            "name": "Олена Коваль",
        }

    def submit(self, status=400):
        return self.post("google-auth", {"credential": "test-credential"},
                         status, HTTP_X_CSRFTOKEN=self.csrf)

    def test_create_and_sign_in_again(self):
        response = self.submit(200)
        tokens = response.json()

        self.verify.assert_called_once_with(
            "test-credential", ANY, "test-client"
        )

        self.assertEqual(set(tokens), {"access"})

        cookie = response.cookies[
            settings.JWT_REFRESH_COOKIE_NAME
        ]

        self.assertTrue(cookie["httponly"])
        self.assertTrue(cookie.value)

        self.post(
            "token-refresh",
            {},
            200,
            HTTP_X_CSRFTOKEN=self.csrf,
        )

        user = User.objects.get()

        self.assertEqual(user.google_sub, "google-user-001")
        self.assertEqual(user.email, "olena@gmail.com")
        self.assertTrue(user.is_active and user.is_email_verified)
        self.assertFalse(user.has_usable_password())

        self.challenge()
        self.submit(200)

        self.assertEqual(User.objects.count(), 1)

    def test_missing_csrf_header(self):
        self.post("google-auth", {"credential": "test-credential"}, 403)
        self.verify.assert_not_called()

    def test_challenge_is_single_use(self):
        self.submit(200)
        self.submit(400)
        self.verify.assert_called_once()

    def test_expired_challenge(self):
        with patch("users.views.time", return_value=time() + 601):
            self.submit()
        self.verify.assert_not_called()

    def test_nonce_mismatch(self):
        self.verify.return_value["nonce"] = "different"
        self.submit()
        self.assertFalse(User.objects.exists())

    def test_bad_credential(self):
        self.verify.side_effect = ValueError
        self.submit()
        self.assertFalse(User.objects.exists())

    def test_google_unavailable(self):
        self.verify.side_effect = TransportError
        self.submit(503)
        self.assertFalse(User.objects.exists())

    def test_unverified_email(self):
        self.verify.return_value["email_verified"] = False
        self.submit()
        self.assertFalse(User.objects.exists())

    def test_missing_claims(self):
        for key in ("sub", "email", "name"):
            with self.subTest(claim=key):
                self.challenge()
                del self.verify.return_value[key]
                self.submit()
        self.assertFalse(User.objects.exists())

    def test_does_not_link_existing_password_account(self):
        user = self.account(email="olena@gmail.com")
        self.submit()
        user.refresh_from_db()
        self.assertIsNone(user.google_sub)
        self.assertEqual(User.objects.count(), 1)

    def test_inactive_google_user(self):
        self.account(google_sub="google-user-001", is_active=False)
        self.submit()

    def test_third_party_email_without_hosted_domain(self):
        self.verify.return_value["email"] = "olena@example.org"
        self.submit()
        self.assertFalse(User.objects.exists())

    def test_name_longer_than_model_limit(self):
        self.verify.return_value["name"] = "А" * 51
        self.submit()
        self.assertFalse(User.objects.exists())

    def test_name_at_model_limit(self):
        self.verify.return_value["name"] = "А" * 50
        self.submit(200)
        self.assertEqual(User.objects.get().full_name, "А" * 50)
