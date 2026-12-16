from django.core.exceptions import ImproperlyConfigured

from google.auth.exceptions import GoogleAuthError, TransportError
from rest_framework.exceptions import APIException

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password

from rest_framework import serializers

from users.services.google import (
    get_or_create_google_user,
    verify_google_token,
)


User = get_user_model()


class UserRegistrationSerializer(serializers.ModelSerializer):
    fullName = serializers.CharField(
        source="full_name",
        max_length=150,
    )

    password = serializers.CharField(
        write_only=True,
        style={"input_type": "password"},
    )

    confirmPassword = serializers.CharField(
        write_only=True,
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

    def validate(self, attrs):
        if attrs["password"] != attrs["confirmPassword"]:
            raise serializers.ValidationError(
                {"confirmPassword": "Passwords do not match."}
            )

        user = User(
            email=attrs.get("email", ""),
            full_name=attrs.get("full_name", ""),
        )

        validate_password(attrs["password"], user=user)

        return attrs


    def create(self, validated_data):
        validated_data.pop("confirmPassword")
        return User.objects.create_user(**validated_data)


class UserProfileSerializer(serializers.ModelSerializer):
    fullName = serializers.CharField(
        source="full_name",
        max_length=150,
    )

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "fullName",
            "is_staff",
        )
        read_only_fields = ("id", "is_staff")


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