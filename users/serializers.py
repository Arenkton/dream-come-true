from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password

from rest_framework import serializers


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
