from django.contrib.auth.models import AbstractUser
from django.core.validators import (
    FileExtensionValidator,
    MaxValueValidator,
    MinValueValidator,
)
from django.db import models
from django.db.models.functions import Lower

from users.managers import UserManager
from users.validators import (
    validate_birth_date,
    validate_image_size,
    validate_person_name,
    validate_phone_number,
)


class User(AbstractUser):
    username = None
    first_name = None
    last_name = None

    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=50)
    is_active = models.BooleanField(default=False)
    is_email_verified = models.BooleanField(default=False)
    google_sub = models.CharField(
        max_length=255,
        unique=True,
        null=True,
        blank=True,
    )

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    objects = UserManager()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower("email"),
                name="unique_user_email_case_insensitive",
            ),
        ]

    def get_full_name(self):
        return self.full_name

    def get_short_name(self):
        return self.full_name

    def __str__(self):
        return self.email


class Profile(models.Model):
    class RecipientCategory(models.TextChoices):
        IDP = "idp", "ВПО"
        ELDERLY = "elderly", "Людина поважного віку"
        CHILD = "child", "Дитина через законного представника"

    class Region(models.TextChoices):
        VINNYTSIA = "vinnytsia", "Вінницька область"
        VOLYN = "volyn", "Волинська область"
        DNIPROPETROVSK = "dnipropetrovsk", "Дніпропетровська область"
        DONETSK = "donetsk", "Донецька область"
        ZHYTOMYR = "zhytomyr", "Житомирська область"
        ZAKARPATTIA = "zakarpattia", "Закарпатська область"
        ZAPORIZHZHIA = "zaporizhzhia", "Запорізька область"
        IVANO_FRANKIVSK = "ivano_frankivsk", "Івано-Франківська область"
        KYIV_REGION = "kyiv_region", "Київська область"
        KIROVOHRAD = "kirovohrad", "Кіровоградська область"
        LUHANSK = "luhansk", "Луганська область"
        LVIV = "lviv", "Львівська область"
        MYKOLAIV = "mykolaiv", "Миколаївська область"
        ODESA = "odesa", "Одеська область"
        POLTAVA = "poltava", "Полтавська область"
        RIVNE = "rivne", "Рівненська область"
        SUMY = "sumy", "Сумська область"
        TERNOPIL = "ternopil", "Тернопільська область"
        KHARKIV = "kharkiv", "Харківська область"
        KHERSON = "kherson", "Херсонська область"
        KHMELNYTSKYI = "khmelnytskyi", "Хмельницька область"
        CHERKASY = "cherkasy", "Черкаська область"
        CHERNIVTSI = "chernivtsi", "Чернівецька область"
        CHERNIHIV = "chernihiv", "Чернігівська область"
        KYIV = "kyiv", "м. Київ"

    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    avatar = models.ImageField(
        upload_to="avatars/",
        blank=True,
        validators=[
            FileExtensionValidator(
                allowed_extensions=["jpg", "jpeg", "png"]
            ),
            validate_image_size,
        ],
    )
    first_name = models.CharField(
        max_length=50,
        blank=True,
        validators=[validate_person_name],
    )
    last_name = models.CharField(
        max_length=50,
        blank=True,
        validators=[validate_person_name],
    )
    phone = models.CharField(
        max_length=20,
        blank=True,
        validators=[validate_phone_number],
    )
    birth_date = models.DateField(
        null=True,
        blank=True,
        validators=[validate_birth_date],
    )
    recipient_category = models.CharField(
        max_length=20,
        choices=RecipientCategory.choices,
        blank=True,
    )
    region = models.CharField(
        max_length=30,
        choices=Region.choices,
        blank=True,
    )
    city = models.CharField(max_length=100, blank=True)
    address = models.CharField(max_length=255, blank=True)
    nova_post_branch = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[
            MinValueValidator(1),
            MaxValueValidator(99999),
        ],
        verbose_name="Номер відділення Нової пошти",
    )
    bio = models.TextField(max_length=1000, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def is_complete(self):
        return all(
            (
                self.first_name,
                self.last_name,
                self.phone,
                self.birth_date,
                self.recipient_category,
                self.region,
                self.city,
                self.address,
                self.nova_post_branch,
            )
        )

    @property
    def can_submit_wish(self):
        return self.is_complete

    def __str__(self):
        return f"Profile of {self.user.email}"
