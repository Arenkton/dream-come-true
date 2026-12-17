from datetime import datetime, timedelta
from smtplib import SMTPException
from unittest.mock import patch

from django.contrib.auth.tokens import default_token_generator
from django.core import mail

from .base import AuthCase, EMAIL, PASSWORD, RESET

NEW = "Violet#92Birch"


class PasswordResetTests(AuthCase):
    def request_reset(self, email=EMAIL, status=200):
        return self.post("password-reset", {"email": email}, status)

    def reset_data(self):
        self.request_reset(EMAIL.upper())
        return {**self.link(RESET, "uid", "token"),
                "password": NEW, "confirmPassword": NEW}

    def test_change_password_and_reject_replay(self):
        self.account()
        data = self.reset_data()
        self.post("password-reset-confirm", data, 200)
        self.login(401, password=PASSWORD)
        self.login(password=NEW)
        self.post("password-reset-confirm", data, 400)

    def test_unknown_email_same_response(self):
        self.account()
        unknown = self.request_reset("unknown@example.org")
        self.assertFalse(mail.outbox)
        self.assertEqual(self.request_reset().json(), unknown.json())
        self.assertEqual(len(mail.outbox), 1)

    def test_inactive_account(self):
        self.account(is_active=False)
        self.request_reset()
        self.assertFalse(mail.outbox)

    def test_unverified_account(self):
        self.account(is_email_verified=False)
        self.request_reset()
        self.assertFalse(mail.outbox)

    def test_google_only_account(self):
        self.account(google_sub="g1", password=None)
        self.request_reset()
        self.assertFalse(mail.outbox)

    def test_invalid_email(self):
        self.request_reset("bad", 400)
        self.assertFalse(mail.outbox)

    def test_email_cooldown(self):
        self.account()
        self.request_reset()
        self.request_reset(EMAIL.upper())
        self.assertEqual(len(mail.outbox), 1)

    def test_ip_limit(self):
        for i in range(5):
            self.request_reset(f"user{i}@example.org")
        self.request_reset(status=429)

    @patch("users.views.send_password_reset_email", side_effect=SMTPException)
    def test_mail_failure_does_not_disclose_account(self, send):
        self.account()
        with self.assertLogs("users.views", level="ERROR"):
            response = self.request_reset()
        send.assert_called_once()
        unknown = self.request_reset("unknown@example.org")
        self.assertEqual(response.json(), unknown.json())

    def test_invalid_link(self):
        user = self.account()
        data = self.reset_data()
        for key in ("uid", "token"):
            with self.subTest(field=key):
                self.post("password-reset-confirm", {**data, key: "invalid"}, 400)
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSWORD))

    def test_reset_expires_after_one_hour(self):
        user = self.account()
        past = datetime.now() - timedelta(seconds=3601)
        with patch.object(default_token_generator, "_now", return_value=past):
            data = self.reset_data()
        self.post("password-reset-confirm", data, 400)
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSWORD))

    def test_bad_password_does_not_consume_link(self):
        self.account()
        data = self.reset_data()
        for value, confirm, field in (
            (NEW, PASSWORD, "confirmPassword"),
            ("weakpassword", "weakpassword", "password"),
        ):
            body = {**data, "password": value, "confirmPassword": confirm}
            response = self.post("password-reset-confirm", body, 400)
            self.assertIn(field, response.json())
        self.post("password-reset-confirm", data, 200)
