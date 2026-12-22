from datetime import datetime, timezone
from unittest.mock import patch

from django.contrib import admin
from django.test import RequestFactory
from django.utils import timezone as local_time
from rest_framework.test import APIClient

from dream.models import Dream, DreamView
from dream.tests.test_dream_api import BASE, MY, DreamCase, url


class DreamViewTests(DreamCase):
    def setUp(self):
        super().setUp()
        self.item = self.published(user=self.other)
        self.path = url(self.item)

    def test_account_counted_once_across_clients(self):
        second = APIClient()
        second.force_authenticate(self.owner)
        for client in (self.client, second):
            self.check(client.get(self.path), 200)
        self.assertFalse(DreamView.objects.get().is_guest)

    def test_guest_sessions_are_independent(self):
        for guest in (APIClient(), APIClient()):
            for _ in range(2):
                self.check(guest.get(self.path), 200)
        self.assertEqual(DreamView.objects.filter(is_guest=True).count(), 2)

    def test_owner_excluded(self):
        self.client.force_authenticate(self.other)
        self.check(self.client.get(self.path), 200)
        self.assertFalse(DreamView.objects.exists())

    def test_only_detail_get_counts(self):
        self.check(self.client.get(BASE), 200)
        self.check(self.client.get(MY), 200)
        self.check(self.client.head(self.path), 200)
        self.check(self.client.get(url(self.published(), "edit")), 200)
        self.assertFalse(DreamView.objects.exists())

    def test_hidden_dreams_excluded(self):
        for item in (self.draft(user=self.other),
                     self.published(deleted_at=local_time.now())):
            self.check(self.client.get(url(item)), 404)
        self.assertFalse(DreamView.objects.exists())

    def test_same_account_can_view_two_dreams(self):
        self.check(self.client.get(self.path), 200)
        self.check(self.client.get(url(self.published(user=self.other))), 200)
        self.assertEqual(DreamView.objects.count(), 2)

    @local_time.override("Europe/Kyiv")
    def test_new_day_at_kyiv_midnight(self):
        with patch("django.utils.timezone.now") as now:
            for hour in (21, 22):
                now.return_value = datetime(
                    2026, 12, 22, hour, 0, tzinfo=timezone.utc
                )
                self.check(self.client.get(self.path), 200)
        self.assertEqual(DreamView.objects.count(), 2)

    def test_admin_total_includes_guests(self):
        self.check(self.client.get(self.path), 200)
        self.check(APIClient().get(self.path), 200)
        model_admin = admin.site._registry[Dream]
        row = model_admin.get_queryset(RequestFactory().get("/")).get(
            pk=self.item.pk
        )
        self.assertEqual(model_admin.view_count(row), 2)
        self.assertEqual(model_admin.guest_count(row), 1)
