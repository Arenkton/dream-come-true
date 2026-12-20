from time import time
from unittest.mock import patch

from django.core import mail

from users.tokens import generate_email_verification_token

from .base import AuthCase, EMAIL, PASSWORD, User, VERIFY


class RegistrationTests(AuthCase):
    def test_registration_stores_hash_and_returns_public_fields(self):
        response = self.register(email=EMAIL.upper(), fullName="  Мар'яна-Ірина  ")
        user = User.objects.get()
        self.assertEqual(response.json(), {
            "id": user.pk, "email": EMAIL, "fullName": "Мар'яна-Ірина",
        })
        self.assertEqual(user.full_name, "Мар'яна-Ірина")
        self.assertTrue(user.check_password(PASSWORD))
        self.assertNotEqual(user.password, PASSWORD)
        self.assertFalse(user.is_active)
        self.assertFalse(user.is_email_verified)
        self.link(VERIFY, "token")

    def test_registration_cannot_grant_privileges(self):
        self.register(is_staff=True, is_superuser=True, is_active=True,
                      is_email_verified=True, google_sub="fake")
        user = User.objects.get()
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertFalse(user.is_active or user.is_email_verified)
        self.assertIsNone(user.google_sub)

    def test_required_fields(self):
        for key in ("email", "fullName", "password", "confirmPassword"):
            with self.subTest(field=key):
                self.assertIn(key, self.register(400, omit=key).json())
        self.assertFalse(User.objects.exists())
        self.assertFalse(mail.outbox)

    def test_invalid_emails(self):
        for email in ("", "user", "a@", "a@b", "a b@example.org", "я@example.org",
                      "a@домен.ua", " " + EMAIL, EMAIL + " ", "a" * 65 + "@x.org"):
            with self.subTest(email=email):
                self.assertIn("email", self.register(400, email=email).json())

    def test_duplicate_email_case_insensitive(self):
        self.account()
        self.assertIn("email", self.register(400, email=EMAIL.upper()).json())
        self.assertEqual(User.objects.count(), 1)
        self.assertFalse(mail.outbox)

    def test_invalid_names(self):
        for name in (" A ", " " * 3, "А" * 51, "Іван2", "Анна!", "---"):
            with self.subTest(name=name):
                self.assertIn("fullName", self.register(400, fullName=name).json())

    def test_minimum_lengths(self):
        self.register(fullName="Ал", password="Qz8!xk72", confirmPassword="Qz8!xk72")

    def test_maximum_lengths(self):
        password = "Qz8!" + "x" * 124
        self.register(fullName="А" * 50, password=password, confirmPassword=password)

    def test_password_policy(self):
        for value in ("Az4!abc", "Az4!" + "x" * 125, "lowercase7!", "UPPERCASE7!",
                      "NoDigits!", "NoSymbols7"):
            with self.subTest(password=value):
                response = self.register(400, password=value, confirmPassword=value)
                self.assertIn("password", response.json())
        self.assertFalse(User.objects.exists())
        self.assertFalse(mail.outbox)

    def test_password_confirmation(self):
        result = self.register(400, confirmPassword=PASSWORD + "x")
        self.assertIn("confirmPassword", result.json())


class VerificationTests(AuthCase):
    def test_follow_email_link_then_login(self):
        self.register()
        self.login(401)
        self.post("verify-email", self.link(VERIFY, "token"), 200)
        user = User.objects.get()
        self.assertTrue(user.is_active and user.is_email_verified)
        self.login()

    def test_used_token_is_rejected(self):
        self.register()
        data = self.link(VERIFY, "token")
        self.post("verify-email", data, 200)
        self.post("verify-email", data, 400)

    def test_tampered_token(self):
        self.register()
        token = self.link(VERIFY, "token")["token"]
        self.post("verify-email", {"token": token + "x"}, 400)
        self.assertFalse(User.objects.get().is_active)

    def test_expired_after_24_hours(self):
        user = self.account(is_active=False, is_email_verified=False)
        with patch("django.core.signing.time.time", return_value=time() - 86401):
            token = generate_email_verification_token(user)
        self.post("verify-email", {"token": token}, 400)
        user.refresh_from_db()
        self.assertFalse(user.is_email_verified or user.is_active)

    def test_old_link_after_email_change(self):
        self.register()
        User.objects.update(email="other@example.org")
        self.post("verify-email", self.link(VERIFY, "token"), 400)
        self.assertFalse(User.objects.get().is_active)


class ProfileTests(AuthCase):
    def test_profile_updates_full_name(self):
        from users.serializers import UserProfileSerializer

        user = self.account()

        serializer = UserProfileSerializer(
            instance=user.profile,
            data={
                "firstName": "Марія",
                "lastName": "Шевченко",
            },
            partial=True,
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        serializer.save()

        user.refresh_from_db()

        self.assertEqual(user.full_name, "Марія Шевченко")
        self.assertEqual(user.profile.first_name, "Марія")
        self.assertEqual(user.profile.last_name, "Шевченко")

    def test_profile_cannot_update_protected_fields(self):
        from users.serializers import UserProfileSerializer

        user = self.account()

        serializer = UserProfileSerializer(
            instance=user.profile,
            data={
                "email": "new@example.org",
                "fullName": "Інше ім'я",
                "isStaff": True,
                "isEmailVerified": False,
            },
            partial=True,
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        serializer.save()

        user.refresh_from_db()

        self.assertEqual(user.email, EMAIL)
        self.assertEqual(user.full_name, "Олена Коваль")
        self.assertFalse(user.is_staff)
        self.assertTrue(user.is_email_verified)

    def test_profile_created_automatically(self):
        user = self.account()

        self.assertTrue(hasattr(user, "profile"))
        self.assertFalse(user.profile.is_complete)
        self.assertFalse(user.profile.can_submit_wish)

    def test_incomplete_name_preserves_full_name(self):
        user = self.account()

        profile = user.profile
        profile.first_name = "Марія"
        profile.save()

        user.refresh_from_db()

        self.assertEqual(user.full_name, "Олена Коваль")
