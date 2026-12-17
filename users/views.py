import logging
from secrets import token_urlsafe
from time import time
from hashlib import sha256
from smtplib import SMTPException

from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.db import transaction
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.throttling import AnonRateThrottle

from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import ValidationError, PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from rest_framework import generics

from users.serializers import (
    UserRegistrationSerializer,
    GoogleAuthSerializer,
    GoogleTokenSerializer,
    GoogleChallengeSerializer,
    EmailVerificationSerializer,
    EmailVerificationResponseSerializer,
    UserLoginSerializer,
    PasswordResetRequestSerializer,
    PasswordResetResponseSerializer,
    PasswordResetConfirmSerializer,
)
from users.services.email import (
    send_verification_email,
    send_password_reset_email,
)


User = get_user_model()
logger = logging.getLogger(__name__)


class UserRegistrationView(generics.CreateAPIView):
    serializer_class = UserRegistrationSerializer
    permission_classes = (AllowAny,)

    def perform_create(self, serializer):
        user = serializer.save()

        transaction.on_commit(
            lambda: send_verification_email(user),
            robust=True,
        )


@method_decorator(never_cache, name="dispatch")
class GoogleChallengeView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(responses=GoogleChallengeSerializer)
    def get(self, request):
        nonce = token_urlsafe(32)

        request.session["google_login_challenge"] = {
            "nonce": nonce,
            "expires_at": int(time()) + 600,
        }

        return Response({
            "csrfToken": get_token(request),
            "nonce": nonce,
        })


@method_decorator(csrf_protect, name="dispatch")
@method_decorator(never_cache, name="dispatch")
class GoogleAuthView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        request=GoogleAuthSerializer,
        responses=GoogleTokenSerializer,
    )
    def post(self, request):
        challenge = request.session.pop(
            "google_login_challenge",
            None,
        )

        if not challenge or challenge["expires_at"] < time():
            raise ValidationError(
                {"credential": "Google login session has expired."}
            )

        serializer = GoogleAuthSerializer(
            data=request.data,
            context={"nonce": challenge["nonce"]},
        )
        serializer.is_valid(raise_exception=True)

        user = serializer.save()

        if not user.is_active:
            raise PermissionDenied("User account is inactive.")

        refresh = RefreshToken.for_user(user)

        return Response({
            "access": str(refresh.access_token),
            "refresh": str(refresh),
        })


class EmailVerificationView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        request=EmailVerificationSerializer,
        responses=EmailVerificationResponseSerializer,
    )
    def post(self, request):
        serializer = EmailVerificationSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        result = serializer.save()

        return Response(result)


class UserLoginView(TokenObtainPairView):
    serializer_class = UserLoginSerializer


class PasswordResetThrottle(AnonRateThrottle):
    rate = "5/min"


class PasswordResetRequestView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()
    throttle_classes = (PasswordResetThrottle,)

    @extend_schema(
        request=PasswordResetRequestSerializer,
        responses=PasswordResetResponseSerializer,
    )
    def post(self, request):
        serializer = PasswordResetRequestSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"]

        email_hash = sha256(email.encode()).hexdigest()
        cache_key = f"password-reset:{email_hash}"

        if cache.add(cache_key, True, timeout=60):
            user = User.objects.filter(
                email__iexact=email,
                is_active=True,
                is_email_verified=True,
            ).first()

            if user and user.has_usable_password():
                try:
                    send_password_reset_email(user)
                except (SMTPException, OSError):
                    logger.error("Password reset email delivery failed.")

        return Response({
            "detail": (
                "If an eligible account exists, "
                "a password reset link has been sent."
            )
        })


class PasswordResetConfirmView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()
    throttle_classes = (PasswordResetThrottle,)

    @extend_schema(
        request=PasswordResetConfirmSerializer,
        responses=PasswordResetResponseSerializer,
    )
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response({
            "detail": "Password successfully reset."
        })
