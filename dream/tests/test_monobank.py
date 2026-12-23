"""Offline regression tests for dream fundraising and sync_monobank_jars."""

from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

import requests
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase
from django.utils import timezone

from dream.models import MonobankJar
from dream.services import fundraising, monobank
from dream.services.monobank import MonobankError, MonobankJarData
from dream.tests.test_dream_api import (
    BASE,
    JAR,
    MONO,
    MY,
    SAVED,
    DreamCase,
    url,
)


def snapshot(balance="0", *, goal="4500", closed=False, key="jar123"):
    return MonobankJarData(
        jar_id=key, title="Test", balance=Decimal(balance),
        goal=Decimal(goal), currency=980, closed=closed,
    )


class JarClientTests(SimpleTestCase):
    def setUp(self):
        self.http = self.enterContext(
            patch("requests.sessions.Session.request")
        )
        self.http.side_effect = AssertionError("Unexpected HTTP request")
        self.get = self.enterContext(patch.object(monobank.requests, "get"))
        self.post = self.enterContext(patch.object(monobank.requests, "post"))
        self.details = {
            "amount": 12345, "goal": 450000, "currency": 980,
            "closed": False, "title": "Test",
        }
        self.get.return_value.json.return_value = self.details
        self.post.return_value.json.return_value = {"extJarId": "jar123"}

    def test_short_id_and_conversion_from_kopecks(self):
        result = monobank.get_jar_by_url(JAR + "/?utm_source=demo")
        self.assertEqual(self.post.call_args.kwargs["json"]["clientId"],
                         "TestJar123")
        self.assertEqual(self.get.call_args.args[0],
                         "https://api.monobank.ua/bank/jar/jar123")
        self.assertEqual(result.balance, Decimal("123.45"))
        self.assertEqual(result.goal, Decimal("4500"))
        self.assertFalse(result.closed)

    def test_long_id_fallback(self):
        self.post.return_value.json.return_value = {"longJarId": "test_1"}
        self.assertEqual(monobank.get_jar_id(JAR), "test_1")

    def test_bad_links_rejected_before_http(self):
        for link in ("http://send.monobank.ua/jar/test",
                     "https://example.com/jar/test",
                     "https://send.monobank.ua/jar/", JAR + "/extra"):
            with self.subTest(link=link), self.assertRaises(MonobankError):
                monobank.get_jar_by_url(link)
        self.post.assert_not_called()
        self.get.assert_not_called()

    def test_error_in_successful_http_response(self):
        self.post.return_value.json.return_value = {"errCode": "bad"}
        with self.assertRaises(MonobankError):
            monobank.get_jar_by_url(JAR)
        self.get.assert_not_called()

    def test_timeout_wrapped_by_client(self):
        self.get.side_effect = requests.Timeout()
        with self.assertRaises(MonobankError):
            monobank.get_jar_data("jar123")

    def test_http_error(self):
        self.get.return_value.raise_for_status.side_effect = (
            requests.HTTPError("503")
        )
        with self.assertRaises(MonobankError):
            monobank.get_jar_data("jar123")

    def test_invalid_json(self):
        self.get.return_value.json.side_effect = (
            requests.exceptions.JSONDecodeError("invalid", "?", 0)
        )
        with self.assertRaises(MonobankError):
            monobank.get_jar_data("jar123")

    def test_invalid_data_rejected(self):
        for data in [
            {}, [], {"errCode": "bad"}, dict(self.details, currency=978),
            dict(self.details, amount=-1), dict(self.details, amount=True),
            dict(self.details, goal=0), dict(self.details, closed="false"),
        ]:
            with self.subTest(data=data), self.assertRaises(MonobankError):
                self.get.return_value.json.return_value = data
                monobank.get_jar_data("jar123")


class FundraisingCase(DreamCase):
    def setUp(self):
        super().setUp()
        self.lookup = self.enterContext(
            patch.object(fundraising, "get_jar_by_url")
        )
        self.lookup.return_value = snapshot("25")
        self.read = self.enterContext(
            patch.object(fundraising, "get_jar_data")
        )
        self.read.return_value = snapshot("30")

    def jar(self, key="jar123", **fields):
        item = self.published(**{**MONO, **fields})
        return MonobankJar.objects.create(
            dream=item, jar_id=key, current_balance=Decimal("25"),
            total_collected=Decimal("25"), goal=Decimal("4500"),
        )


class JarPublicationTests(FundraisingCase):
    def test_starting_balance_counts_once(self):
        item = self.draft(**MONO)
        self.publish(item)
        jar = MonobankJar.objects.get(dream=item)
        self.assertEqual(jar.current_balance, Decimal("25"))
        self.assertEqual(jar.total_collected, Decimal("25"))
        self.assertIsNotNone(jar.last_synced_at)
        self.publish(item, 400)
        self.lookup.assert_called_once_with(JAR)

    def test_unavailable_bank_keeps_draft(self):
        self.lookup.side_effect = MonobankError("Unavailable")
        item = self.draft(**MONO)
        self.publish(item, 400)
        item.refresh_from_db()
        self.assertEqual(item.status, "draft")
        self.assertIsNone(item.published_at)
        self.assertFalse(MonobankJar.objects.exists())

    def test_closed_or_mismatched_goal_rejected(self):
        for data in (snapshot(closed=True), snapshot(goal="5000")):
            with self.subTest(data=data):
                self.lookup.return_value = data
                self.publish(self.draft(**MONO), 400)
        self.assertFalse(MonobankJar.objects.exists())

    def test_full_at_publication(self):
        self.lookup.return_value = snapshot("4500")
        item = self.draft(**MONO)
        self.publish(item)
        jar = MonobankJar.objects.get(dream=item)
        self.assertIsNotNone(jar.completed_at)
        self.assertFalse(jar.is_active)

    def test_duplicate_jar_never_transfers_to_another_dream(self):
        first = self.jar(user=self.other)
        item = self.draft(**MONO)
        self.publish(item, 400)
        item.refresh_from_db()
        self.assertEqual(item.status, "draft")
        self.assertEqual(MonobankJar.objects.get().dream_id, first.dream_id)

    def test_quota_failure_leaves_no_jar(self):
        for _ in range(3):
            self.published()
        self.publish(self.draft(**MONO), 400)
        self.assertFalse(MonobankJar.objects.exists())

    def test_locked_fields_and_allowed_description(self):
        item = self.jar().dream
        for changes in [
            {"budget": "4200.00"}, {"monobank_url": JAR + "X"},
            {"fulfillment_method": "delivery", "monobank_url": "",
             "product_url": "https://example.com/product"},
        ]:
            with self.subTest(changes=changes):
                self.change(item, 400, **changes)
        self.change(item, description="Оновлена історія")
        item.refresh_from_db()
        self.assertEqual(item.description, "Оновлена історія")
        self.assertEqual(item.monobank_url, JAR)
        self.assertEqual(item.budget, Decimal("4500"))

    def test_fundraising_visible_without_private_bank_fields(self):
        item = self.jar().dream
        self.check(self.client.post(url(item, "save")), 201)
        for endpoint in (BASE, MY, SAVED, url(item)):
            with self.subTest(path=endpoint):
                data = self.check(self.client.get(endpoint), 200)
                row = data["results"][0] if "results" in data else data
                info = row["fundraising"]
                self.assertEqual(Decimal(info["total_collected"]), 25)
                self.assertEqual(Decimal(info["remaining_amount"]), 4475)
                self.assertTrue(info["is_active"])
                for key in ("current_balance", "jar_id", "iban", "ownerName"):
                    self.assertNotIn(key, info)

    def test_delivery_has_null_fundraising(self):
        item = self.published()
        data = self.check(self.client.get(url(item)), 200)
        self.assertIsNone(data["fundraising"])


class SyncTests(FundraisingCase):
    def test_withdrawal_then_new_growth_and_repeated_balance(self):
        jar = self.jar()
        for balance, total in [(50, 50), (10, 50), (40, 80),
                               (40, 80), (0, 80), (20, 100)]:
            with self.subTest(balance=balance, total=total):
                self.read.return_value = snapshot(balance)
                fundraising.sync_monobank_jar(jar=jar)
                jar.refresh_from_db()
                self.assertEqual(jar.current_balance, balance)
                self.assertEqual(jar.total_collected, total)

    def test_fractional_amounts_are_exact(self):
        jar = self.jar()
        self.read.return_value = snapshot("25.01")
        fundraising.sync_monobank_jar(jar=jar)
        jar.refresh_from_db()
        self.assertEqual(jar.total_collected, Decimal("25.01"))

    def test_overshoot_caps_progress_and_fulfills_dream(self):
        jar = self.jar()
        self.read.return_value = snapshot("4700")
        fundraising.sync_monobank_jar(jar=jar)
        jar.refresh_from_db()
        self.assertEqual(jar.total_collected, 4700)
        self.assertEqual(jar.remaining_amount, 0)
        self.assertEqual(jar.progress_percentage, 100)
        self.assertTrue(jar.is_completed)
        self.assertIsNotNone(jar.completed_at)
        jar.dream.refresh_from_db()

        self.assertEqual(jar.dream.status, "fulfilled")
        self.assertIsNotNone(jar.dream.fulfilled_at)
        fundraising.sync_monobank_jar(jar=jar)
        self.read.assert_called_once()

    def test_early_closure_stops_without_completion(self):
        jar = self.jar()
        self.read.return_value = snapshot(0, closed=True)
        fundraising.sync_monobank_jar(jar=jar)
        jar.refresh_from_db()
        self.assertTrue(jar.is_closed)
        self.assertFalse(jar.is_active)
        self.assertFalse(jar.is_completed)
        self.assertIsNone(jar.completed_at)
        self.assertEqual(jar.total_collected, 25)
        fundraising.sync_monobank_jar(jar=jar)
        self.read.assert_called_once()

    def test_stale_snapshot_cannot_overwrite_fresher_sync(self):
        jar = self.jar()
        stale = MonobankJar.objects.get(pk=jar.pk)
        fundraising.sync_monobank_jar(jar=jar)
        self.read.return_value = snapshot(90)
        fundraising.sync_monobank_jar(jar=stale)
        jar.refresh_from_db()
        self.assertEqual(jar.total_collected, 30)
        self.assertEqual(jar.current_balance, 30)

    def test_network_failure_keeps_previous_data(self):
        jar = self.jar()
        self.read.side_effect = MonobankError("Timeout")
        with self.assertRaises(MonobankError):
            fundraising.sync_monobank_jar(jar=jar)
        jar.refresh_from_db()
        self.assertEqual(jar.total_collected, 25)
        self.assertEqual(jar.current_balance, 25)
        self.assertIsNone(jar.last_synced_at)


class CommandTests(FundraisingCase):
    def run_sync(self, *args):
        call_command("sync_monobank_jars", *args,
                     stdout=StringIO(), stderr=StringIO())

    def test_recent_skipped_until_forced(self):
        jar = self.jar()
        jar.last_synced_at = timezone.now()
        jar.save()
        self.run_sync()
        self.read.assert_not_called()
        self.run_sync("--force")
        self.read.assert_called_once_with(jar.jar_id)

    def test_overdue_jar(self):
        jar = self.jar()
        jar.last_synced_at = timezone.now() - timedelta(minutes=6)
        jar.save()
        self.run_sync()
        self.read.assert_called_once_with(jar.jar_id)

    def test_only_selected_database_id(self):
        self.jar("other")
        target = self.jar()
        self.run_sync("--jar-id", str(target.pk))
        self.read.assert_called_once_with(target.jar_id)

    def test_force_skips_inactive_even_if_not_synced(self):
        closed = self.jar("closed")
        closed.is_closed = True
        closed.save()
        full = self.jar("full")
        full.total_collected = full.goal
        full.save()
        self.jar("removed", deleted_at=timezone.now())
        for state in ("draft", "reserved", "fulfilled"):
            self.jar(state, status=state)
        self.run_sync("--force")
        self.read.assert_not_called()

    def test_error_does_not_stop_next_jar(self):
        first = self.jar("first")
        second = self.jar()
        self.read.side_effect = [MonobankError("Offline"), snapshot(42)]
        with self.assertRaises(CommandError):
            self.run_sync()
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(first.total_collected, 25)
        self.assertEqual(second.total_collected, 42)
