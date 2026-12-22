from rest_framework.routers import DefaultRouter

from dream.views import (
    CancellationRequestViewSet,
    DreamViewSet,
    ReservationViewSet,
)


router = DefaultRouter()

router.register(
    "dreams",
    DreamViewSet,
    basename="dream",
)

router.register(
    "reservations",
    ReservationViewSet,
    basename="reservation",
)

router.register(
    "cancellation-requests",
    CancellationRequestViewSet,
    basename="cancellation-request",
)

urlpatterns = router.urls
