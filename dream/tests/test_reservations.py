"""Regression tests for delivery reservations and automatic fulfillment."""

from datetime import timedelta
from decimal import Decimal

from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

from dream.models import (
    Reservation, ReservationCancellationRequest, SavedDream,
)
from dream.services.cancellation import review_cancellation_request
from dream.services.fundraising import sync_monobank_jar
from dream.tests.test_dream_api import MONO, MY, SAVED, DreamCase, url, user
from dream.tests.test_monobank import FundraisingCase, snapshot


RESERVATIONS = "/api/v1/reservations/"
REQUESTS = "/api/v1/cancellation-requests/"
REASON = "Подарунок досі не отримано."


class ApiCheckMixin:
    def check(self, response, code):
        self.assertTrue(
            hasattr(response, "data"),
            f"Expected DRF response for {response.request['PATH_INFO']}, "
            f"got HTTP {response.status_code}. Check URL registration.",
        )
        return super().check(response, code)


class ReservationTests(ApiCheckMixin, DreamCase):
    def setUp(self):
        super().setUp()
        self.item = self.published()
        self.helper = user("helper", complete=False)
        self.client.force_authenticate(self.helper)

    def reserve(self):
        response = self.client.post(url(self.item, "reserve"))
        data = self.check(response, 201)
        record = Reservation.objects.get(dream=self.item)
        self.assertEqual(data["id"], record.pk)
        self.assertEqual(data["status"], "active")
        self.assertNotIn("expires_at", data)
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, "reserved")
        self.detail = f"{RESERVATIONS}{record.pk}/"
        return record

    def request_release(self):
        self.client.force_authenticate(self.owner)
        response = self.client.post(
            url(self.item, "request-cancellation"),
            {"reason": REASON}, format="json",
        )
        data = self.check(response, 201)
        request = ReservationCancellationRequest.objects.get(pk=data["id"])
        self.assertEqual(request.requested_by_id, self.owner.pk)
        self.assertEqual(request.status, "pending")
        return request

    def test_guest_cannot_reserve(self):
        self.client.force_authenticate(None)
        self.check(self.client.post(url(self.item, "reserve")), 401)
        self.assertFalse(Reservation.objects.exists())

    def test_incomplete_profile_and_untrusted_email(self):
        response = self.client.post(
            url(self.item, "reserve"),
            {"email": self.other.email, "user": self.other.pk},
            format="json",
        )
        self.check(response, 201)
        record = Reservation.objects.get(dream=self.item)
        self.assertEqual(record.user_id, self.helper.pk)
        self.assertEqual(record.email, self.helper.email)

    def test_owner_cannot_reserve_own_dream(self):
        self.client.force_authenticate(self.owner)
        self.check(self.client.post(url(self.item, "reserve")), 400)
        self.assertFalse(Reservation.objects.exists())

    def test_monobank_cannot_be_reserved(self):
        item = self.published(**MONO)
        self.check(self.client.post(url(item, "reserve")), 400)
        self.assertFalse(Reservation.objects.filter(dream=item).exists())

    def test_draft_and_deleted_dream_are_unavailable(self):
        for item in (self.draft(), self.published(deleted_at=timezone.now())):
            with self.subTest(pk=item.pk):
                self.check(self.client.post(url(item, "reserve")), 404)
        self.assertFalse(Reservation.objects.exists())

    def test_old_reservation_stays_active_and_exclusive(self):
        record = self.reserve()
        Reservation.objects.filter(pk=record.pk).update(
            created_at=timezone.now() - timedelta(days=365)
        )
        self.check(self.client.get(self.detail + "delivery/"), 200)
        self.client.force_authenticate(self.other)
        self.check(self.client.post(url(self.item, "reserve")), 404)
        record.refresh_from_db()
        self.assertEqual(record.status, "active")
        records = Reservation.objects.filter(dream=self.item)
        self.assertEqual(records.count(), 1)

    def test_catalog_and_saved_dream_return_after_cancel(self):
        saved = SavedDream.objects.create(user=self.helper, dream=self.item)
        published_at = self.item.published_at
        self.assertIn(self.item.pk, self.ids(SAVED))
        record = self.reserve()
        self.assertNotIn(self.item.pk, self.ids())
        self.assertNotIn(self.item.pk, self.ids(SAVED))
        self.assertTrue(SavedDream.objects.filter(pk=saved.pk).exists())
        self.check(self.client.post(self.detail + "cancel/"), 200)
        record.refresh_from_db()
        self.item.refresh_from_db()
        self.assertEqual(record.status, "cancelled")
        self.assertIsNotNone(record.cancelled_at)
        self.assertEqual(self.item.status, "published")
        self.assertEqual(self.item.published_at, published_at)
        self.assertIn(self.item.pk, self.ids())
        self.assertIn(self.item.pk, self.ids(SAVED))
        self.check(self.client.post(self.detail + "cancel/"), 400)

    def test_delivery_data_is_private(self):
        record = self.reserve()
        data = self.check(self.client.get(self.detail), 200)
        self.assertNotIn("phone", data)
        self.assertNotIn("nova_post_branch_name", data)
        delivery = self.detail + "delivery/"
        response = self.client.get(delivery)
        data = self.check(response, 200)
        profile = self.owner.profile
        self.assertEqual(data["phone"], profile.phone)
        self.assertEqual(data["nova_post_branch_name"],
                         profile.nova_post_branch_name)
        self.assertIn("no-store", response.get("Cache-Control", ""))
        self.assertIn(record.pk, self.ids(RESERVATIONS))
        self.client.force_authenticate(self.other)
        self.assertNotIn(record.pk, self.ids(RESERVATIONS))
        self.check(self.client.get(self.detail), 404)
        self.check(self.client.get(delivery), 404)
        self.check(self.client.post(self.detail + "cancel/"), 404)
        self.client.force_authenticate(None)
        self.check(self.client.get(delivery), 401)

    def test_new_reservation_does_not_restore_old_access(self):
        old = self.reserve()
        self.check(self.client.post(self.detail + "cancel/"), 200)
        self.client.force_authenticate(self.other)
        self.check(self.client.post(url(self.item, "reserve")), 201)
        self.client.force_authenticate(self.helper)
        self.check(self.client.get(self.detail + "delivery/"), 403)
        self.assertEqual(self.ids(RESERVATIONS), [old.pk])

    def test_only_owner_can_request_release(self):
        self.reserve()
        path = url(self.item, "request-cancellation")
        self.check(self.client.post(path, {"reason": REASON}), 404)
        request = self.request_release()
        self.assertIn(request.pk, self.ids(REQUESTS))
        self.check(self.client.post(path, {"reason": REASON}), 400)
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, "reserved")
        self.client.force_authenticate(self.helper)
        self.assertNotIn(request.pk, self.ids(REQUESTS))
        self.check(self.client.get(f"{REQUESTS}{request.pk}/"), 404)

    def test_reason_length(self):
        self.reserve()
        self.client.force_authenticate(self.owner)
        path = url(self.item, "request-cancellation")
        for size in (0, 9, 2001):
            with self.subTest(size=size):
                self.check(self.client.post(path, {"reason": "a" * size}), 400)
        self.assertFalse(ReservationCancellationRequest.objects.exists())

    def test_helper_cancel_resolves_pending_request(self):
        self.reserve()
        request = self.request_release()
        self.client.force_authenticate(self.helper)
        self.check(self.client.post(self.detail + "cancel/"), 200)
        request.refresh_from_db()
        self.assertEqual(request.status, "resolved")
        self.check(self.client.get(self.detail + "delivery/"), 403)

    def test_only_owner_can_confirm_delivery_once(self):
        record = self.reserve()
        path = url(self.item, "fulfill")
        self.check(self.client.post(path), 404)
        request = self.request_release()
        self.check(self.client.post(path), 200)
        self.item.refresh_from_db()
        record.refresh_from_db()
        request.refresh_from_db()
        self.assertEqual(self.item.status, "fulfilled")
        self.assertIsNotNone(self.item.fulfilled_at)
        self.assertEqual(record.status, "completed")
        self.assertIsNotNone(record.completed_at)
        self.assertEqual(request.status, "resolved")
        self.assertIn(self.item.pk, self.ids(MY))
        self.check(self.client.post(path), 404)
        self.client.force_authenticate(self.helper)
        self.assertNotIn(self.item.pk, self.ids())
        self.check(self.client.get(self.detail + "delivery/"), 403)
        self.check(self.client.post(self.detail + "cancel/"), 400)

    def test_regular_user_cannot_review(self):
        self.reserve()
        request = self.request_release()
        with self.assertRaises(PermissionDenied):
            review_cancellation_request(
                request_id=request.pk, admin_user=self.owner,
                decision="approved",
            )
        request.refresh_from_db()
        self.assertEqual(request.status, "pending")

    def test_rejection_then_new_request_and_approval(self):
        record = self.reserve()
        moderator = user("moderator")
        moderator.is_staff = moderator.is_superuser = True
        moderator.save()
        rejected = self.request_release()
        review_cancellation_request(
            request_id=rejected.pk, admin_user=moderator,
            decision="rejected", comment="  Уточніть деталі.  ",
        )
        rejected.refresh_from_db()
        record.refresh_from_db()
        self.item.refresh_from_db()
        self.assertEqual(rejected.status, "rejected")
        self.assertEqual(rejected.admin_comment, "Уточніть деталі.")
        self.assertEqual(record.status, "active")
        self.assertEqual(self.item.status, "reserved")
        approved = self.request_release()
        self.assertNotEqual(approved.pk, rejected.pk)
        review_cancellation_request(
            request_id=approved.pk, admin_user=moderator, decision="approved",
        )
        approved.refresh_from_db()
        record.refresh_from_db()
        self.item.refresh_from_db()
        self.assertEqual(approved.status, "approved")
        self.assertEqual(approved.reviewed_by_id, moderator.pk)
        self.assertIsNotNone(approved.reviewed_at)
        self.assertEqual(record.status, "cancelled")
        self.assertEqual(self.item.status, "published")
        with self.assertRaises(ValidationError):
            review_cancellation_request(
                request_id=approved.pk, admin_user=moderator,
                decision="rejected", comment="Повторний розгляд",
            )


class AutomaticFulfillmentTests(ApiCheckMixin, FundraisingCase):
    def test_owner_cannot_manually_fulfill_jar(self):
        item = self.jar().dream
        self.check(self.client.post(url(item, "fulfill")), 404)
        item.refresh_from_db()
        self.assertEqual(item.status, "published")

    def test_full_at_publication(self):
        self.lookup.return_value = snapshot("4500")
        item = self.draft(**MONO)
        self.publish(item)
        item.refresh_from_db()
        self.assertEqual(item.status, "fulfilled")
        self.assertIsNotNone(item.fulfilled_at)
        self.assertNotIn(item.pk, self.ids())

    def test_closed_below_goal_does_not_fulfill(self):
        jar = self.jar()
        self.read.return_value = snapshot("4499.99", closed=True)
        jar = sync_monobank_jar(jar=jar)
        item = jar.dream
        item.refresh_from_db()
        self.assertTrue(jar.is_closed)
        self.assertFalse(jar.is_completed)
        self.assertEqual(item.status, "published")
        self.assertIsNone(item.fulfilled_at)

    def test_cumulative_goal_after_withdrawal(self):
        jar = self.jar()
        item = jar.dream
        self.read.return_value = snapshot("0")
        jar = sync_monobank_jar(jar=jar)
        self.assertEqual(jar.total_collected, Decimal("25"))
        self.read.return_value = snapshot("4474.99")
        jar = sync_monobank_jar(jar=jar)
        item.refresh_from_db()
        self.assertEqual(jar.total_collected, Decimal("4499.99"))
        self.assertEqual(item.status, "published")
        self.read.return_value = snapshot("4475")
        jar = sync_monobank_jar(jar=jar)
        item.refresh_from_db()
        self.assertEqual(jar.total_collected, Decimal("4500"))
        self.assertEqual(jar.current_balance, Decimal("4475"))
        self.assertEqual(item.status, "fulfilled")
        self.assertIsNotNone(item.fulfilled_at)
        completed = item.fulfilled_at
        sync_monobank_jar(jar=jar)
        item.refresh_from_db()
        self.assertEqual(item.fulfilled_at, completed)
        self.assertEqual(self.read.call_count, 3)
