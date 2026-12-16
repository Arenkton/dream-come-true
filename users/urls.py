from django.urls import path

from rest_framework_simplejwt.views import TokenRefreshView

from users.views import (
    UserRegistrationView,
    GoogleChallengeView,
    GoogleAuthView,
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
]

app_name = "users"
