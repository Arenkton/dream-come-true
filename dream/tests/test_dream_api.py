"""Run from the project root: python manage.py test dream.test_dream_api."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import override_settings
from django.utils import timezone
from PIL import Image
from rest_framework.test import APITestCase

from dream.models import Dream, SavedDream
from dream.services.monobank import MonobankJarData
from users.models import Profile


BASE = "/api/v1/dreams/"
MY = BASE + "my/"
SAVED = BASE + "saved/"
JAR = "https://send.monobank.ua/jar/TestJar123"
DELIVERY = {
    "title": "Acoustic guitar",
    "description": "Для занять музикою",
    "budget": "4500.00",
    "recipient_category": "idp",
    "age": 28,
    "fulfillment_method": "delivery",
    "product_url": "https://example.com/guitar",
}
MONO = {
    **DELIVERY,
    "product_url": "",
    "fulfillment_method": "monobank",
    "monobank_url": JAR,
}


def url(dream, action=""):
    return f"{BASE}{dream.pk}/" + (f"{action}/" if action else "")


def user(name, complete=True):
    account = get_user_model().objects.create_user(
        email=f"{name}@example.com",
        full_name="Олена Коваль",
        is_active=True,
        is_email_verified=True,
    )
    if complete:
        Profile.objects.update_or_create(
            user=account,
            defaults={
                "first_name": "Олена",
                "last_name": "Коваль",
                "birth_date": date(1995, 1, 1),
                "phone": "+380671234567",
                "recipient_category": "idp",
                "nova_post_branch_id": 123,
                "nova_post_branch_name": "Відділення №1",
            },
        )
    account.refresh_from_db()
    return account


@override_settings(
    STORAGES={
        "default": {
            "BACKEND": "django.core.files.storage.InMemoryStorage",
        },
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }
)
class DreamCase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = user("owner")
        cls.other = user("other")

    def setUp(self):
        self.client.force_authenticate(self.owner)
        self.enterContext(patch(
            "requests.sessions.Session.request",
            side_effect=AssertionError("Unexpected external HTTP request"),
        ))

    def draft(self, **fields):
        return Dream.objects.create(
            **{"user": self.owner, **DELIVERY, **fields}
        )

    def published(self, **fields):
        return self.draft(**{
            "status": "published",
            "published_at": timezone.now(),
            **fields,
        })

    def check(self, response, code):
        self.assertEqual(response.status_code, code, response.data)
        return response.data

    def ids(self, path=BASE, **query):
        data = self.check(self.client.get(path, query), 200)
        return [row["id"] for row in data["results"]]

    def publish(self, dream, code=200):
        return self.check(self.client.post(url(dream, "publish")), code)

    def change(self, dream, code=200, **fields):
        response = self.client.patch(url(dream), fields, format="json")
        return self.check(response, code)


class AccessTests(DreamCase):
    def test_guest_cannot_write_or_read_private_lists(self):
        item = self.published()
        self.client.force_authenticate(None)
        for method, path in [
            ("post", BASE), ("get", MY), ("get", SAVED),
            ("get", url(item, "edit")), ("post", url(item, "publish")),
            ("patch", url(item)), ("delete", url(item)),
            ("post", url(item, "save")), ("delete", url(item, "save")),
        ]:
            with self.subTest(method=method, path=path):
                self.check(getattr(self.client, method)(path), 401)

    def test_incomplete_profile_cannot_create_or_publish(self):
        account = user("incomplete", complete=False)
        item = self.draft(user=account)
        self.client.force_authenticate(account)
        self.check(self.client.post(BASE, DELIVERY, format="json"), 403)
        self.publish(item, 403)
        self.assertEqual(Dream.objects.count(), 1)

    def test_create_ignores_forged_owner_and_status(self):
        payload = {"user": self.other.pk, "status": "published",
                   "title": "Гітара"}
        data = self.check(self.client.post(BASE, payload, format="json"), 201)
        item = Dream.objects.get(pk=data["id"])
        self.assertEqual(item.user_id, self.owner.pk)
        self.assertEqual(item.status, "draft")
        self.assertIsNone(item.published_at)

    def test_my_list_includes_private_states_only_for_owner(self):
        mine = [self.draft(), self.published(), self.draft(status="reserved"),
                self.draft(status="fulfilled")]
        self.draft(user=self.other)
        self.published(deleted_at=timezone.now())
        self.assertCountEqual(self.ids(MY), [d.pk for d in mine])

    def test_owner_edit_form_returns_private_draft(self):
        item = self.draft()
        self.check(self.client.get(url(item)), 404)
        data = self.check(self.client.get(url(item, "edit")), 200)
        self.assertEqual(data["product_url"], item.product_url)

    def test_other_user_cannot_modify_or_publish(self):
        item = self.draft(user=self.other)
        self.change(item, 404, title="Changed")
        self.publish(item, 404)
        self.check(self.client.get(url(item, "edit")), 404)
        self.check(self.client.delete(url(item)), 404)
        item.refresh_from_db()
        self.assertEqual(item.title, DELIVERY["title"])
        self.assertIsNone(item.deleted_at)

    def test_reserved_and_fulfilled_are_locked(self):
        for state in ("reserved", "fulfilled"):
            with self.subTest(state=state):
                item = self.published(status=state)
                self.change(item, 404, budget="900.00")
                self.check(self.client.delete(url(item)), 404)

    def test_soft_delete_hides_without_removing_row(self):
        for item in (self.draft(), self.published()):
            self.check(self.client.delete(url(item)), 204)
            item.refresh_from_db()
            self.assertIsNotNone(item.deleted_at)
            self.check(self.client.delete(url(item)), 404)
            self.check(self.client.get(url(item)), 404)
            self.check(self.client.get(url(item, "edit")), 404)
            self.assertNotIn(item.pk, self.ids(MY))
            self.assertNotIn(item.pk, self.ids())


class ValidationTests(DreamCase):
    def test_invalid_fields(self):
        for key, value in [
            ("title", "ab"), ("title", "x" * 151),
            ("description", "x" * 3001), ("age", 0), ("age", 121),
            ("budget", "-1"), ("budget", "0"), ("budget", "1.001"),
            ("recipient_category", "unknown"), ("fulfillment_method", "cash"),
            ("product_url", "invalid"),
            ("monobank_url", "https://example.com/jar/123"),
            ("monobank_url", "http://send.monobank.ua/jar/123"),
            ("monobank_url", "https://send.monobank.ua/jar/"),
        ]:
            with self.subTest(field=key, value=str(value)[:25]):
                response = self.client.post(BASE, {key: value}, format="json")
                self.assertIn(key, self.check(response, 400))
        self.assertFalse(Dream.objects.exists())

    def test_cannot_mix_methods(self):
        for payload in [
            {**DELIVERY, "monobank_url": JAR},
            {**MONO, "fulfillment_method": "delivery"},
            {**DELIVERY, "fulfillment_method": "monobank"},
        ]:
            with self.subTest(payload=payload):
                self.check(self.client.post(BASE, payload, format="json"), 400)

    def test_patch_checks_existing_link(self):
        item = self.draft()
        self.change(item, 400, monobank_url=JAR)
        item.refresh_from_db()
        self.assertEqual(item.monobank_url, "")

    def test_published_delivery_cannot_switch_to_jar(self):
        item = self.published()
        first = item.published_at
        self.change(item, 400, fulfillment_method="monobank",
                    product_url="", monobank_url=JAR)
        item.refresh_from_db()
        self.assertEqual(item.monobank_url, "")
        self.assertEqual(item.product_url, DELIVERY["product_url"])
        self.assertEqual(item.fulfillment_method, "delivery")
        self.assertEqual(item.published_at, first)
        self.assertEqual(item.status, "published")

    def test_published_dream_cannot_lose_required_data(self):
        item = self.published()
        for key, value in [
            ("title", ""), ("description", "  "), ("budget", None),
            ("age", None), ("recipient_category", ""),
            ("fulfillment_method", ""), ("product_url", ""),
        ]:
            with self.subTest(key=key):
                self.change(item, 400, **{key: value})
        item.refresh_from_db()
        self.assertEqual(item.title, DELIVERY["title"])

    def test_partial_draft_update_preserves_other_fields(self):
        item = self.draft()
        self.change(item, budget="123.50", status="published")
        item.refresh_from_db()
        self.assertEqual(str(item.budget), "123.50")
        self.assertEqual(item.title, DELIVERY["title"])
        self.assertEqual(item.status, "draft")


class PublicationTests(DreamCase):
    @patch("dream.services.fundraising.get_jar_by_url")
    def test_both_methods_publish_without_picture(self, fetch):
        fetch.return_value = MonobankJarData(
            jar_id="test123", title="Test", balance=Decimal("0"),
            goal=Decimal(MONO["budget"]), currency=980, closed=False,
        )
        for payload in (DELIVERY, MONO):
            item = self.draft(**payload)
            data = self.publish(item)
            self.assertEqual(data["status"], "published")
            item.refresh_from_db()
            self.assertIsNotNone(item.published_at)
            self.assertIn(item.pk, self.ids())
        fetch.assert_called_once_with(JAR)

    def test_incomplete_draft_stays_private(self):
        item = Dream.objects.create(user=self.owner, title="Гітара")
        errors = self.publish(item, 400)
        for key in ("budget", "age", "description", "recipient_category",
                    "fulfillment_method"):
            self.assertIn(key, errors)
        item.refresh_from_db()
        self.assertEqual(item.status, "draft")
        self.assertIsNone(item.published_at)

    def test_matching_link_required(self):
        for method, field in [
            ("delivery", "product_url"), ("monobank", "monobank_url")
        ]:
            item = self.draft(fulfillment_method=method, product_url="")
            self.assertIn(field, self.publish(item, 400))

    def test_second_publish_rejected(self):
        item = self.draft()
        self.publish(item)
        self.publish(item, 400)

    def test_quota_includes_deleted_but_allows_new_drafts(self):
        first = self.draft()
        self.publish(first)
        self.publish(self.draft())
        self.publish(self.draft())
        self.check(self.client.delete(url(first)), 204)
        response = self.client.post(BASE, DELIVERY, format="json")
        result = self.check(response, 201)
        fourth = Dream.objects.get(pk=result["id"])
        self.publish(fourth, 400)
        fourth.refresh_from_db()
        self.assertIsNone(fourth.published_at)
        self.assertEqual(fourth.status, "draft")

    def test_quota_is_per_user(self):
        for _ in range(3):
            self.published(user=self.other)
        self.publish(self.draft())

    def test_reserved_and_fulfilled_still_count(self):
        for state in ("published", "reserved", "fulfilled"):
            self.published(status=state)
        self.publish(self.draft(), 400)

    def test_returned_draft_keeps_original_publication_date(self):
        first = timezone.now()
        item = self.draft(published_at=first)
        self.published()
        self.published()
        self.publish(item)
        item.refresh_from_db()
        self.assertEqual(item.published_at, first)

    @timezone.override("Europe/Kyiv")
    def test_quota_resets_at_local_new_year(self):
        midnight = datetime(2027, 1, 1, tzinfo=ZoneInfo("Europe/Kyiv"))
        before = midnight - timedelta(seconds=1)
        for _ in range(3):
            self.published(published_at=before)
        item = self.draft()
        with patch("dream.services.publication.timezone.now") as now:
            now.return_value = before
            self.publish(item, 400)
            now.return_value = midnight
            self.publish(item)


class CatalogTests(DreamCase):
    def test_guest_sees_only_public_data(self):
        item = self.published()
        self.draft()
        self.published(status="reserved")
        self.published(status="fulfilled")
        self.published(deleted_at=timezone.now())
        self.client.force_authenticate(None)
        self.assertEqual(self.ids(), [item.pk])
        data = self.check(self.client.get(url(item)), 200)
        self.assertFalse(data["is_saved"])
        self.assertEqual(data["recipient_name"], "Олена")
        self.assertEqual(data["product_url"], DELIVERY["product_url"])
        for field in ("phone", "email", "user", "birth_date",
                      "nova_post_branch_name", "nova_post_branch_id"):
            self.assertNotIn(field, data)

    def test_homepage_and_second_page(self):
        items = [self.published() for _ in range(5)]
        expected = [item.pk for item in reversed(items)]
        page = self.check(self.client.get(BASE, {"quantity": 3}), 200)
        self.assertEqual(page["count"], 5)
        self.assertIsNotNone(page["next"])
        self.assertIsNone(page["previous"])
        self.assertEqual([x["id"] for x in page["results"]], expected[:3])
        self.assertEqual(self.ids(quantity=3, page=2), expected[3:])

    def test_default_page_size(self):
        for _ in range(13):
            self.published()
        self.assertEqual(len(self.ids()), 12)

    def test_combined_filters_and_inclusive_boundaries(self):
        a = self.published(budget="500.00")
        b = self.published(budget="5000.00")
        self.published(budget="5000.01")
        self.published(budget="499.99")
        self.published(recipient_category="child")
        self.published(title="Violin")
        self.published(**MONO)
        result = self.ids(search="GUIT", category="idp", min_price=500,
                          max_price=5000, fulfillment_method="delivery")
        self.assertCountEqual(result, [a.pk, b.pk])

    def test_guest_ids_never_reveal_hidden_items(self):
        a = self.published()
        b = self.draft()
        c = self.published(deleted_at=timezone.now())
        self.client.force_authenticate(None)
        query = f"{a.pk},{b.pk},{c.pk},{a.pk}"
        self.assertEqual(self.ids(ids=query), [a.pk])

    def test_invalid_queries(self):
        for query in [
            {"min_price": 500, "max_price": 100}, {"min_price": -1},
            {"category": "wrong"}, {"fulfillment_method": "wrong"},
            {"ids": "1,b"}, {"ids": "0"}, {"ids": "1,"},
            {"ids": ",".join(str(i) for i in range(1, 102))},
        ]:
            with self.subTest(query=query):
                self.check(self.client.get(BASE, query), 400)

    def test_empty_search_result(self):
        self.published()
        data = self.check(self.client.get(BASE, {"search": "xyz"}), 200)
        self.assertEqual(data, {
            "count": 0, "next": None, "previous": None, "results": [],
        })


class WishlistTests(DreamCase):
    def test_save_twice_returns_one_row_and_updates_flags(self):
        item = self.published(user=self.other)
        path = url(item, "save")
        self.check(self.client.post(path), 201)
        self.check(self.client.post(path), 200)
        self.assertEqual(SavedDream.objects.count(), 1)
        self.assertEqual(self.ids(SAVED), [item.pk])
        self.assertTrue(self.client.get(BASE).data["results"][0]["is_saved"])
        self.assertTrue(self.client.get(url(item)).data["is_saved"])
        self.check(self.client.delete(path), 204)
        self.check(self.client.delete(path), 204)
        self.assertEqual(self.ids(SAVED), [])
        self.assertFalse(self.client.get(url(item)).data["is_saved"])

    def test_saves_are_private_and_isolated(self):
        item = self.published()
        SavedDream.objects.create(user=self.owner, dream=item)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.ids(SAVED), [])
        self.assertFalse(self.client.get(url(item)).data["is_saved"])
        self.check(self.client.delete(url(item, "save")), 204)
        self.assertTrue(SavedDream.objects.filter(user=self.owner).exists())

    def test_hidden_dreams_cannot_be_saved(self):
        for item in (self.draft(), self.published(status="reserved"),
                     self.published(deleted_at=timezone.now())):
            self.check(self.client.post(url(item, "save")), 404)
        self.assertFalse(SavedDream.objects.exists())

    def test_saved_list_sorted_by_save_time_and_hides_deleted(self):
        first = self.published()
        second = self.published()
        for item in (second, first):
            self.check(self.client.post(url(item, "save")), 201)
        self.assertEqual(self.ids(SAVED), [first.pk, second.pk])
        self.check(self.client.delete(url(first)), 204)
        self.assertEqual(self.ids(SAVED), [second.pk])

    def test_unique_constraint_in_database(self):
        item = self.published()
        SavedDream.objects.create(user=self.owner, dream=item)
        with self.assertRaises(IntegrityError), transaction.atomic():
            SavedDream.objects.create(user=self.owner, dream=item)


class ImageTests(DreamCase):
    @staticmethod
    def photo(name="photo.png", padding=0):
        stream = BytesIO()
        Image.new("RGB", (4, 4), "blue").save(stream, format="PNG")
        return SimpleUploadedFile(
            name, stream.getvalue() + bytes(padding), content_type="image/png"
        )

    def upload(self, item, photo, code=200):
        response = self.client.patch(
            url(item), {"image": photo}, format="multipart"
        )
        return self.check(response, code)

    def test_upload_replace_and_clear_after_commit(self):
        item = self.draft()
        self.upload(item, self.photo())
        item.refresh_from_db()
        storage = item.image.storage
        first = item.image.name
        self.assertTrue(storage.exists(first))
        with self.captureOnCommitCallbacks(execute=True):
            self.upload(item, self.photo("new.png"))
            self.assertTrue(storage.exists(first))
        item.refresh_from_db()
        second = item.image.name
        self.assertNotEqual(first, second)
        self.assertFalse(storage.exists(first))
        self.assertTrue(storage.exists(second))
        with self.captureOnCommitCallbacks(execute=True):
            data = self.change(item, image=None)
        self.assertIsNone(data["image"])
        self.assertFalse(storage.exists(second))

    def test_text_patch_keeps_photo(self):
        item = self.draft()
        self.upload(item, self.photo())
        item.refresh_from_db()
        name = item.image.name
        with self.captureOnCommitCallbacks(execute=True):
            self.change(item, title="New title")
        item.refresh_from_db()
        self.assertEqual(item.image.name, name)
        self.assertTrue(item.image.storage.exists(name))

    def test_fake_image_rejected(self):
        fake = SimpleUploadedFile("bad.png", b"invalid", "image/png")
        self.assertIn("image", self.upload(self.draft(), fake, 400))

    def test_disallowed_extension_rejected(self):
        photo = self.photo("wrong.txt")
        self.assertIn("image", self.upload(self.draft(), photo, 400))

    def test_over_five_mb_rejected(self):
        photo = self.photo(padding=5 * 1024 * 1024)
        self.assertIn("image", self.upload(self.draft(), photo, 400))
