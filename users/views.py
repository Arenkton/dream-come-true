from secrets import token_urlsafe
from time import time

from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.db import transaction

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
)
from users.services.email import send_verification_email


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
