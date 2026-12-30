from contextlib import closing

from django.db import connection, transaction
from django.test import skipUnlessDBFeature
from django.utils import timezone
from rest_framework.test import APITransactionTestCase

from dream.models import Dream, Reservation, ReservationCancellationRequest
from dream.tests.test_dream_api import BASE, MY, DreamCase, url, user


MODERATION = BASE + "moderation/"


class ModerationTests(DreamCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.admin = user("moderator", complete=False)
        cls.admin.is_staff = True
        cls.admin.save(update_fields=["is_staff"])

    def setUp(self):
        super().setUp()
        self.client.force_authenticate(self.admin)

    def test_staff_list_is_private_paginated_and_excludes_all_drafts(self):
        visible = [self.published(status=state) for state in (
            Dream.Status.PUBLISHED, Dream.Status.RESERVED, Dream.Status.FULFILLED,
        )]
        own_draft = self.draft(user=self.admin)
        self.draft()
        self.published(deleted_at=timezone.now())

        self.assertCountEqual(self.ids(MODERATION), [d.pk for d in visible])
        self.assertEqual(self.ids(MY), [own_draft.pk])
        first_page = self.check(self.client.get(MODERATION, {"quantity": 1}), 200)
        self.assertEqual(first_page["count"], 3)
        self.assertEqual(len(first_page["results"]), 1)
        self.assertEqual(self.ids(), [visible[0].pk])
        self.client.force_authenticate(self.other)
        self.check(self.client.get(MODERATION), 403)
        self.client.force_authenticate(None)
        self.check(self.client.get(MODERATION), 401)

    def test_staff_can_edit_and_soft_delete_foreign_non_drafts(self):
        for state in (Dream.Status.PUBLISHED, Dream.Status.RESERVED, Dream.Status.FULFILLED):
            with self.subTest(state=state):
                item = self.published(status=state)
                self.check(self.client.get(url(item, "edit")), 200)
                self.change(item, title="Нова назва", user=self.admin.pk, status="draft")
                item.refresh_from_db()
                self.assertEqual(item.title, "Нова назва")
                self.assertEqual(item.user_id, self.owner.pk)
                self.assertEqual(item.status, state)
                self.check(self.client.delete(url(item)), 204)
                item.refresh_from_db()
                self.assertIsNotNone(item.deleted_at)
                self.check(self.client.get(url(item, "edit")), 404)
                self.change(item, 404, title="Ще одна зміна")
                self.check(self.client.delete(url(item)), 404)

    def test_staff_cannot_moderate_foreign_draft(self):
        item = self.draft()
        self.check(self.client.get(url(item, "edit")), 404)
        self.change(item, 404, title="Чужа чернетка")
        self.check(self.client.delete(url(item)), 404)
        item.refresh_from_db()
        self.assertIsNone(item.deleted_at)
        # As an owner the same account can still use its own draft.
        own = self.draft(user=self.admin)
        self.change(own, title="Моя чернетка")
        self.check(self.client.delete(url(own)), 204)

    def test_regular_user_cannot_moderate_foreign_non_drafts(self):
        self.client.force_authenticate(self.other)
        for state in (Dream.Status.PUBLISHED, Dream.Status.RESERVED, Dream.Status.FULFILLED):
            with self.subTest(state=state):
                item = self.published(status=state)
                self.check(self.client.get(url(item, "edit")), 404)
                self.change(item, 404, title="Чужа мрія")
                self.check(self.client.delete(url(item)), 404)

    def test_staff_edits_preserve_fulfillment_rules(self):
        item = self.published(status=Dream.Status.RESERVED)
        self.change(item, 400, description="")
        self.change(item, 400, fulfillment_method="monobank", product_url="",
                    monobank_url="https://send.monobank.ua/jar/TestJar123")
        self.check(self.client.post(url(item, "fulfill")), 404)
        item.refresh_from_db()
        self.assertEqual(item.fulfillment_method, Dream.FulfillmentMethod.DELIVERY)
        self.assertEqual(item.status, Dream.Status.RESERVED)

    def test_deletion_cancels_active_reservation_and_resolves_pending_request(self):
        item = self.published()
        self.client.force_authenticate(self.other)
        self.check(self.client.post(url(item, "reserve")), 201)
        self.client.force_authenticate(self.owner)
        self.check(self.client.post(url(item, "request-cancellation"),
                                    {"reason": "Потрібна допомога"}, format="json"), 201)
        self.client.force_authenticate(self.admin)
        self.check(self.client.delete(url(item)), 204)
        item.refresh_from_db()
        self.assertIsNotNone(item.deleted_at)
        reservation = Reservation.objects.get(dream=item)
        self.assertEqual(reservation.status, Reservation.Status.CANCELLED)
        self.assertIsNotNone(reservation.cancelled_at)
        request = reservation.cancellation_requests.get()
        self.assertEqual(request.status, ReservationCancellationRequest.Status.RESOLVED)
        self.assertIsNotNone(request.reviewed_at)
        self.assertNotIn(item.pk, self.ids(MODERATION))
        self.assertNotIn(item.pk, self.ids())
        self.client.force_authenticate(self.other)
        self.check(self.client.get(f"/api/v1/reservations/{reservation.pk}/delivery/"), 403)


@skipUnlessDBFeature("has_select_for_update_skip_locked")
class ConcurrentDeletionTests(APITransactionTestCase):
    def test_locked_reservation_can_be_deleted_after_retry(self):
        owner = user("owner")
        helper = user("helper")
        staff = user("admin", complete=False)
        staff.is_staff = True
        staff.save(update_fields=["is_staff"])

        item = Dream.objects.create(user=owner, status=Dream.Status.RESERVED)
        reservation = Reservation.objects.create(dream=item, user=helper, email=helper.email)
        self.client.force_authenticate(staff)

        with closing(connection.copy()) as concurrent:
            concurrent.set_autocommit(False)
            with concurrent.cursor() as cursor:
                cursor.execute("SELECT id FROM dream_reservation WHERE id = %s FOR UPDATE",
                               [reservation.pk])
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute("SET LOCAL lock_timeout = '3s'")
                self.assertEqual(self.client.delete(url(item)).status_code, 409)
            item.refresh_from_db()
            self.assertIsNone(item.deleted_at)
            reservation.refresh_from_db()
            self.assertEqual(reservation.status, Reservation.Status.ACTIVE)
            concurrent.rollback()

        self.assertEqual(self.client.delete(url(item)).status_code, 204)
        reservation.refresh_from_db()
        self.assertEqual(reservation.status, Reservation.Status.CANCELLED)
