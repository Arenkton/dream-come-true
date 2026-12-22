from django.urls import path

from delivery.views import BranchSearchView


app_name = "delivery"

urlpatterns = [
    path(
        "branches/",
        BranchSearchView.as_view(),
        name="branch-search",
    ),
]
