from django.core.exceptions import (
    ImproperlyConfigured,
    ValidationError,
)

from google.auth.exceptions import GoogleAuthError, TransportError
from rest_framework.exceptions import APIException
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import IntegrityError, transaction
from django.core.signing import BadSignature, SignatureExpired
from django.contrib.auth.tokens import default_token_generator
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode

from rest_framework import serializers

from users.validators import (
    EMAIL_PATTERN,
    validate_birth_date,
    validate_person_name,
)
from users.services.google import (
    get_or_create_google_user,
    verify_google_token,
)
from users.tokens import verify_email_verification_token
from users.models import Profile
from delivery.services.nova_post import get_branch_by_id


User = get_user_model()


class UserRegistrationSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(
        max_length=254,
        trim_whitespace=False,
    )

    fullName = serializers.CharField(
        source="full_name",
        min_length=2,
        max_length=50,
        trim_whitespace=True,
        validators=[validate_person_name],
    )

    password = serializers.CharField(
        write_only=True,
        min_length=8,
        max_length=128,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    confirmPassword = serializers.CharField(
        write_only=True,
        min_length=8,
        max_length=128,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "fullName",
            "password",
            "confirmPassword",
        )
        read_only_fields = ("id",)

    def validate_email(self, value):
        if not EMAIL_PATTERN.fullmatch(value):
            raise serializers.ValidationError(
                "Invalid email format."
            )

        if len(value.split("@")[0]) > 64:
            raise serializers.ValidationError(
                "Invalid email format."
            )

        email = value.lower()

        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError(
                "This email is already registered."
            )

        return email

    def validate(self, attrs):
        if attrs["password"] != attrs["confirmPassword"]:
            raise serializers.ValidationError(
                {"confirmPassword": "Passwords do not match."}
            )

        user = User(
            email=attrs.get("email"),
            full_name=attrs.get("full_name"),
        )

        try:
            validate_password(attrs["password"], user=user)
        except ValidationError as error:
            raise serializers.ValidationError(
                {"password": error.messages}
            ) from error

        return attrs

    def create(self, validated_data):
        validated_data.pop("confirmPassword")

        try:
            with transaction.atomic():
                return User.objects.create_user(**validated_data)
        except IntegrityError as error:
            if User.objects.filter(
                email__iexact=validated_data["email"]
            ).exists():
                raise serializers.ValidationError(
                    {"email": "This email is already registered."}
                ) from error

            raise


class UserProfileSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(
        source="user.id",
        read_only=True,
    )
    email = serializers.EmailField(
        source="user.email",
        read_only=True,
    )
    fullName = serializers.CharField(
        source="user.full_name",
        read_only=True,
    )
    firstName = serializers.CharField(
        source="first_name",
        min_length=2,
        max_length=50,
        required=False,
        allow_blank=True,
        validators=[validate_person_name],
    )
    lastName = serializers.CharField(
        source="last_name",
        min_length=2,
        max_length=50,
        required=False,
        allow_blank=True,
        validators=[validate_person_name],
    )
    birthDate = serializers.DateField(
        source="birth_date",
        required=False,
        allow_null=True,
        validators=[validate_birth_date],
    )
    recipientCategory = serializers.ChoiceField(
        source="recipient_category",
        choices=Profile.RecipientCategory.choices,
        required=False,
        allow_blank=True,
    )
    city = serializers.CharField(
        min_length=2,
        max_length=100,
        required=False,
        allow_blank=True,
    )
    novaPostBranchId = serializers.IntegerField(
        source="nova_post_branch_id",
        min_value=1,
        max_value=9223372036854775807,
        required=False,
        allow_null=True,
    )
    novaPostBranchName = serializers.CharField(
        source="nova_post_branch_name",
        read_only=True,
    )
    novaPostCityId = serializers.IntegerField(
        min_value=1,
        required=False,
        write_only=True,
    )
    isEmailVerified = serializers.BooleanField(
        source="user.is_email_verified",
        read_only=True,
    )
    isComplete = serializers.BooleanField(
        source="is_complete",
        read_only=True,
    )
    canSubmitWish = serializers.BooleanField(
        source="can_submit_wish",
        read_only=True,
    )
    isStaff = serializers.BooleanField(
        source="user.is_staff",
        read_only=True,
    )

    class Meta:
        model = Profile
        fields = (
            "id",
            "email",
            "fullName",
            "firstName",
            "lastName",
            "avatar",
            "phone",
            "birthDate",
            "recipientCategory",
            "region",
            "city",
            "novaPostBranchId",
            "novaPostBranchName",
            "novaPostCityId",
            "bio",
            "isEmailVerified",
            "isComplete",
            "canSubmitWish",
            "isStaff",
        )
        extra_kwargs = {
            "avatar": {
                "required": False,
                "allow_null": True,
            },
        }

    def validate(self, attrs):
        attrs = super().validate(attrs)

        city_id = attrs.pop("novaPostCityId", None)

        if "nova_post_branch_id" not in attrs:
            return attrs

        branch_id = attrs["nova_post_branch_id"]

        if branch_id is None:
            attrs["nova_post_branch_name"] = ""
            return attrs

        if city_id is None:
            raise serializers.ValidationError(
                {
                    "novaPostCityId": (
                        "City ID is required when selecting a branch."
                    )
                }
            )

        branch = get_branch_by_id(
            branch_id=branch_id,
            city_id=city_id,
        )

        if branch is None:
            raise serializers.ValidationError(
                {
                    "novaPostBranchId": (
                        "Selected Nova Post branch does not exist "
                        "or is unavailable."
                    )
                }
            )

        attrs["nova_post_branch_name"] = branch["label"]

        return attrs

    def update(self, instance, validated_data):
        old_avatar = instance.avatar
        avatar_changed = "avatar" in validated_data

        instance = super().update(instance, validated_data)

        if (
                avatar_changed
                and old_avatar
                and old_avatar.name != instance.avatar.name
        ):
            storage = old_avatar.storage
            old_name = old_avatar.name

            transaction.on_commit(
                lambda: storage.delete(old_name),
                robust=True,
            )

        return instance


class GoogleAuthUnavailable(APIException):
    status_code = 503
    default_detail = "Google authentication is unavailable."


class GoogleAuthSerializer(serializers.Serializer):
    credential = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
    )

    def validate_credential(self, value):
        try:
            google_data = verify_google_token(value)
        except (ImproperlyConfigured, TransportError) as error:
            raise GoogleAuthUnavailable() from error
        except (ValueError, GoogleAuthError) as error:
            raise serializers.ValidationError(
                "Invalid Google credential."
            ) from error

        if google_data.get("nonce") != self.context["nonce"]:
            raise serializers.ValidationError(
                "Invalid Google login session."
            )

        return google_data

    def create(self, validated_data):
        try:
            return get_or_create_google_user(
                validated_data["credential"]
            )
        except ValueError as error:
            raise serializers.ValidationError(
                {"credential": str(error)}
            ) from error


class GoogleChallengeSerializer(serializers.Serializer):
    csrfToken = serializers.CharField()
    nonce = serializers.CharField()


class EmailVerificationSerializer(serializers.Serializer):
    token = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
    )

    def validate_token(self, value):
        try:
            token_data = verify_email_verification_token(value)

        except SignatureExpired as error:
            raise serializers.ValidationError(
                "Verification link has expired."
            ) from error

        except BadSignature as error:
            raise serializers.ValidationError(
                "Invalid verification token."
            ) from error

        return token_data

    def create(self, validated_data):
        token_data = validated_data["token"]

        updated = User.objects.filter(
            pk=token_data["user_id"],
            email=token_data["email"],
            is_active=False,
            is_email_verified=False,
            google_sub__isnull=True,
            is_staff=False,
            is_superuser=False,
        ).update(
            is_active=True,
            is_email_verified=True,
        )

        if updated != 1:
            raise serializers.ValidationError(
                {"token": "Invalid or already used verification link."}
            )

        return {
            "detail": "Email successfully verified."
        }


class EmailVerificationResponseSerializer(serializers.Serializer):
    detail = serializers.CharField()


class UserLoginSerializer(TokenObtainPairSerializer):

    def validate(self, attrs):
        attrs["email"] = attrs["email"].strip().lower()
        return super().validate(attrs)


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)

    def validate_email(self, value):
        return value.lower()


class PasswordResetResponseSerializer(serializers.Serializer):
    detail = serializers.CharField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField(max_length=128)
    token = serializers.CharField(max_length=256)

    password = serializers.CharField(
        write_only=True,
        min_length=8,
        max_length=128,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    confirmPassword = serializers.CharField(
        write_only=True,
        min_length=8,
        max_length=128,
        trim_whitespace=False,
        style={"input_type": "password"},
    )

    def validate(self, attrs):
        if attrs["password"] != attrs["confirmPassword"]:
            raise serializers.ValidationError(
                {"confirmPassword": "Passwords do not match."}
            )

        try:
            user_id = int(force_str(urlsafe_base64_decode(attrs["uid"])))

            if not 0 < user_id < 2**63:
                raise ValueError

            user = User.objects.get(
                pk=user_id,
                is_active=True,
                is_email_verified=True,
            )

        except (ValueError, TypeError, User.DoesNotExist) as error:
            raise serializers.ValidationError(
                {"token": "Invalid or expired reset link."}
            ) from error

        if (
            not user.has_usable_password()
            or not default_token_generator.check_token(user, attrs["token"])
        ):
            raise serializers.ValidationError(
                {"token": "Invalid or expired reset link."}
            )

        try:
            validate_password(attrs["password"], user=user)
        except ValidationError as error:
            raise serializers.ValidationError(
                {"password": error.messages}
            ) from error

        attrs["user"] = user
        return attrs

    def create(self, validated_data):
        user = validated_data["user"]
        old_password_hash = user.password

        user.set_password(validated_data["password"])

        updated = User.objects.filter(
            pk=user.pk,
            password=old_password_hash,
            is_active=True,
            is_email_verified=True,
        ).update(password=user.password)

        if not updated:
            raise serializers.ValidationError(
                {"token": "Invalid or expired reset link."}
            )

        return user


class AccessTokenSerializer(serializers.Serializer):
    access = serializers.CharField()


class CSRFTokenSerializer(serializers.Serializer):
    csrfToken = serializers.CharField()


class ChoiceSerializer(serializers.Serializer):
    value = serializers.CharField()
    label = serializers.CharField()


class ProfileChoicesSerializer(serializers.Serializer):
    regions = ChoiceSerializer(many=True)
    recipientCategories = ChoiceSerializer(many=True)
