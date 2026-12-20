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
    validate_person_name,
)
from users.services.google import (
    get_or_create_google_user,
    verify_google_token,
)
from users.tokens import verify_email_verification_token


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
    fullName = serializers.CharField(
        source="full_name",
        min_length=2,
        max_length=50,
        trim_whitespace=True,
        validators=[validate_person_name],
    )

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "fullName",
            "is_staff",
        )
        read_only_fields = ("id", "email", "is_staff")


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
