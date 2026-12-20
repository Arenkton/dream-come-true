import logging
from secrets import token_urlsafe
from time import time
from hashlib import sha256
from smtplib import SMTPException
from django.conf import settings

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
from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)
from rest_framework_simplejwt.exceptions import (
    InvalidToken,
    TokenError,
)

from rest_framework import generics
from rest_framework import status

from users.services.cookies import (
    set_refresh_cookie,
    delete_refresh_cookie,
)
from users.serializers import (
    UserRegistrationSerializer,
    GoogleAuthSerializer,
    GoogleChallengeSerializer,
    EmailVerificationSerializer,
    EmailVerificationResponseSerializer,
    UserLoginSerializer,
    PasswordResetRequestSerializer,
    PasswordResetResponseSerializer,
    PasswordResetConfirmSerializer,
    AccessTokenSerializer,
    CSRFTokenSerializer,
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
        responses=AccessTokenSerializer,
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

        response = Response({
            "access": str(refresh.access_token),
        })

        set_refresh_cookie(response, str(refresh))

        return response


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


@method_decorator(csrf_protect, name="dispatch")
@method_decorator(never_cache, name="dispatch")
class UserLoginView(TokenObtainPairView):
    serializer_class = UserLoginSerializer

    @extend_schema(
        request=UserLoginSerializer,
        responses=AccessTokenSerializer,
    )
    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)

        refresh_token = response.data.pop("refresh")

        set_refresh_cookie(response, refresh_token)

        return response


@method_decorator(csrf_protect, name="dispatch")
@method_decorator(never_cache, name="dispatch")
class CookieTokenRefreshView(TokenRefreshView):

    @extend_schema(
        request=None,
        responses=AccessTokenSerializer,
    )
    def post(self, request, *args, **kwargs):
        refresh_token = request.COOKIES.get(
            settings.JWT_REFRESH_COOKIE_NAME
        )

        if not refresh_token:
            raise InvalidToken("Refresh token is missing.")

        serializer = self.get_serializer(
            data={"refresh": refresh_token}
        )

        try:
            serializer.is_valid(raise_exception=True)
        except TokenError as error:
            raise InvalidToken(str(error)) from error

        response = Response({
            "access": serializer.validated_data["access"],
        })

        if "refresh" in serializer.validated_data:
            set_refresh_cookie(
                response,
                serializer.validated_data["refresh"],
            )

        return response


@method_decorator(csrf_protect, name="dispatch")
@method_decorator(never_cache, name="dispatch")
class UserLogoutView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(
        request=None,
        responses={204: None},
    )
    def post(self, request):
        refresh_token = request.COOKIES.get(
            settings.JWT_REFRESH_COOKIE_NAME
        )

        if refresh_token:
            try:
                token = RefreshToken(refresh_token)
                token.blacklist()
            except TokenError:
                pass

        response = Response(
            status=status.HTTP_204_NO_CONTENT
        )

        delete_refresh_cookie(response)

        return response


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


@method_decorator(never_cache, name="dispatch")
class CSRFTokenView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(responses=CSRFTokenSerializer)
    def get(self, request):
        return Response({
            "csrfToken": get_token(request),
        })
