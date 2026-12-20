from django.urls import path

from users.views import (
    UserRegistrationView,
    GoogleChallengeView,
    GoogleAuthView,
    EmailVerificationView,
    UserLoginView,
    PasswordResetRequestView,
    PasswordResetConfirmView,
    CSRFTokenView,
    CookieTokenRefreshView,
    UserLogoutView,
    UserProfileView,
    ProfileChoicesView,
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
        CookieTokenRefreshView.as_view(),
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
        UserLogoutView.as_view(),
        name="logout",
    ),
    path(
        "csrf/",
        CSRFTokenView.as_view(),
        name="csrf-token",
    ),
    path(
        "me/",
        UserProfileView.as_view(),
        name="me",
    ),
    path(
        "profile/choices/",
        ProfileChoicesView.as_view(),
        name="profile-choices",
    ),
]

app_name = "users"
