from datetime import timedelta

from django.db import IntegrityError, transaction
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from .base import AuthCase, EMAIL, PASSWORD, User


class ManagerTests(AuthCase):
    def test_missing_email(self):
        for email in (None, "", "   "):
            with self.subTest(email=email), self.assertRaises(ValueError):
                User.objects.create_user(email=email)

    def test_superuser(self):
        user = User.objects.create_superuser(
            EMAIL.upper(), PASSWORD, full_name="Admin"
        )
        self.assertTrue(user.is_staff and user.is_superuser and user.is_active)
        self.assertTrue(user.check_password(PASSWORD))
        self.assertEqual(user.email, EMAIL)

    def test_superuser_flags_required(self):
        for flag in ("is_staff", "is_superuser", "is_active"):
            with self.subTest(flag=flag), self.assertRaises(ValueError):
                User.objects.create_superuser(
                    EMAIL, PASSWORD, full_name="Admin", **{flag: False}
                )

    def test_database_enforces_case_insensitive_uniqueness(self):
        self.account()
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create(email=EMAIL.upper(), full_name="Another")


class SessionTests(AuthCase):
    def test_login_normalizes_email_and_issues_valid_pair(self):
        user = self.account()
        data = self.login(email=EMAIL.upper()).json()
        for key, token_class in (("access", AccessToken), ("refresh", RefreshToken)):
            token = token_class(data[key])
            self.assertEqual(str(token["user_id"]), str(user.pk))

    def test_wrong_password(self):
        self.account()
        self.login(401, password="wrong")

    def test_unknown_user(self):
        self.login(401)

    def test_deactivated_user(self):
        self.account(is_active=False)
        self.login(401)

    def test_refresh_issues_access(self):
        user = self.account()
        refresh = self.login().json()["refresh"]
        data = self.post("token-refresh", {"refresh": refresh}, 200).json()
        self.assertEqual(str(AccessToken(data["access"])["user_id"]), str(user.pk))

    def test_expired_refresh(self):
        refresh = RefreshToken.for_user(self.account())
        refresh.set_exp(lifetime=timedelta(seconds=-5))
        self.post("token-refresh", {"refresh": str(refresh)}, 401)

    def test_logout_revokes_only_current_session(self):
        self.account()
        current = {"refresh": self.login().json()["refresh"]}
        other = {"refresh": self.login().json()["refresh"]}
        self.post("logout", current, 200)
        self.post("token-refresh", current, 401)
        self.post("token-refresh", other, 200)

    def test_access_cannot_replace_refresh(self):
        self.account()
        payload = {"refresh": self.login().json()["access"]}
        self.post("logout", payload, 401)
        self.post("token-refresh", payload, 401)

    def test_missing_refresh(self):
        for route in ("logout", "token-refresh"):
            with self.subTest(route=route):
                self.assertIn("refresh", self.post(route, {}, 400).json())
