from django.core.exceptions import(
    ImproperlyConfigured,
    ValidationError,
)

from google.auth.exceptions import GoogleAuthError, TransportError
from rest_framework.exceptions import APIException

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import IntegrityError, transaction

from rest_framework import serializers

from users.validators import (
    EMAIL_PATTERN,
    validate_person_name,
)
from users.services.google import (
    get_or_create_google_user,
    verify_google_token,
)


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


class GoogleTokenSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()


class GoogleChallengeSerializer(serializers.Serializer):
    csrfToken = serializers.CharField()
    nonce = serializers.CharField()