from datetime import timedelta

from django.db import IntegrityError, transaction
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken
from django.conf import settings
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APIClient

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
        response = self.login(email=EMAIL.upper())
        data = response.json()

        self.assertEqual(set(data), {"access"})

        access = AccessToken(data["access"])
        refresh = RefreshToken(
            response.cookies[
                settings.JWT_REFRESH_COOKIE_NAME
            ].value
        )

        self.assertEqual(str(access["user_id"]), str(user.pk))
        self.assertEqual(str(refresh["user_id"]), str(user.pk))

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
        self.login()

        response = self.post("token-refresh", {}, 200)
        data = response.json()

        self.assertEqual(set(data), {"access"})

        access = AccessToken(data["access"])
        self.assertEqual(str(access["user_id"]), str(user.pk))

    def test_expired_refresh(self):
        refresh = RefreshToken.for_user(self.account())
        refresh.set_exp(lifetime=timedelta(seconds=-5))

        self.client.cookies[
            settings.JWT_REFRESH_COOKIE_NAME
        ] = str(refresh)

        self.post("token-refresh", {}, 401)

    def test_logout_revokes_only_current_session(self):
        self.account()
        cookie_name = settings.JWT_REFRESH_COOKIE_NAME

        current = self.login().cookies[cookie_name].value
        other = self.login().cookies[cookie_name].value

        self.client.cookies[cookie_name] = current
        self.post("logout", {}, 204)

        self.client.cookies[cookie_name] = current
        self.post("token-refresh", {}, 401)

        self.client.cookies[cookie_name] = other
        self.post("token-refresh", {}, 200)

    def test_access_cannot_replace_refresh(self):
        self.account()
        access = self.login().json()["access"]

        self.client.cookies[
            settings.JWT_REFRESH_COOKIE_NAME
        ] = access

        self.post("token-refresh", {}, 401)

    def test_missing_refresh(self):
        self.post("token-refresh", {}, 401)

    def test_logout_without_cookie(self):
        self.post("logout", {}, 204)

    def test_logout_deletes_cookie(self):
        self.account()
        self.login()

        response = self.post("logout", {}, 204)
        cookie = response.cookies[
            settings.JWT_REFRESH_COOKIE_NAME
        ]

        self.assertEqual(cookie.value, "")
        self.assertEqual(cookie["max-age"], 0)
        self.assertEqual(
            cookie["path"],
            settings.JWT_REFRESH_COOKIE_PATH,
        )

    @override_settings(
        JWT_REFRESH_COOKIE_SECURE=True,
        JWT_REFRESH_COOKIE_SAMESITE="Lax",
    )
    def test_refresh_cookie_security(self):
        self.account()
        response = self.login()

        cookie = response.cookies[
            settings.JWT_REFRESH_COOKIE_NAME
        ]

        self.assertTrue(cookie["httponly"])
        self.assertTrue(cookie["secure"])
        self.assertEqual(cookie["samesite"], "Lax")
        self.assertEqual(cookie["path"], "/api/v1/auth/")
        self.assertEqual(
            cookie["max-age"],
            settings.JWT_REFRESH_COOKIE_MAX_AGE,
        )

    def test_refresh_token_in_body_is_ignored(self):
        refresh = RefreshToken.for_user(self.account())

        self.post(
            "token-refresh",
            {"refresh": str(refresh)},
            401,
        )


class CSRFTests(AuthCase):
    def setUp(self):
        super().setUp()
        self.client = APIClient(enforce_csrf_checks=True)

    def test_csrf_endpoint(self):
        response = self.client.get(reverse("users:csrf-token"))

        self.assertEqual(response.status_code, 200)
        self.assertIn("csrfToken", response.json())
        self.assertIn("no-store", response["Cache-Control"])

    def test_login_without_csrf(self):
        self.account()
        self.login(403)

    def test_refresh_without_csrf(self):
        refresh = RefreshToken.for_user(self.account())

        self.client.cookies[
            settings.JWT_REFRESH_COOKIE_NAME
        ] = str(refresh)

        self.post("token-refresh", {}, 403)

    def test_logout_without_csrf(self):
        refresh = RefreshToken.for_user(self.account())

        self.client.cookies[
            settings.JWT_REFRESH_COOKIE_NAME
        ] = str(refresh)

        self.post("logout", {}, 403)

    def test_full_authentication_flow(self):
        self.account()

        response = self.client.get(reverse("users:csrf-token"))
        csrf_token = response.json()["csrfToken"]

        headers = {"HTTP_X_CSRFTOKEN": csrf_token}

        login = self.post(
            "login",
            {"email": EMAIL, "password": PASSWORD},
            200,
            **headers,
        )

        self.assertIn("access", login.json())
        self.assertNotIn("refresh", login.json())

        self.post("token-refresh", {}, 200, **headers)
        self.post("logout", {}, 204, **headers)
        self.post("token-refresh", {}, 401, **headers)
