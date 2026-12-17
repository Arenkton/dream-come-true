from django.urls import path

from rest_framework_simplejwt.views import (
    TokenBlacklistView,
    TokenRefreshView,
)

from users.views import (
    UserRegistrationView,
    GoogleChallengeView,
    GoogleAuthView,
    EmailVerificationView,
    UserLoginView,
    PasswordResetRequestView,
    PasswordResetConfirmView,
)


urlpatterns = [
    path(
        "register/",
        UserRegistrationView.as_view(),
        name="register",
    ),
    path(
        "google/challenge/",
        GoogleChallengeView.as_view(),
        name="google-challenge",
    ),
    path(
        "google/",
        GoogleAuthView.as_view(),
        name="google-auth",
    ),
    path(
        "token/refresh/",
        TokenRefreshView.as_view(),
        name="token-refresh",
    ),
    path(
        "verify-email/",
        EmailVerificationView.as_view(),
        name="verify-email",
    ),
    path(
        "login/",
        UserLoginView.as_view(),
        name="login",
    ),
    path(
        "password/reset/",
        PasswordResetRequestView.as_view(),
        name="password-reset",
    ),
    path(
        "password/reset/confirm/",
        PasswordResetConfirmView.as_view(),
        name="password-reset-confirm",
    ),
    path(
        "logout/",
        TokenBlacklistView.as_view(),
        name="logout",
    ),
]

app_name = "users"
