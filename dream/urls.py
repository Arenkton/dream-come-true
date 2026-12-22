from rest_framework.routers import DefaultRouter

from dream.views import DreamViewSet


router = DefaultRouter()

router.register(
    "",
    DreamViewSet,
    basename="dream",
)

urlpatterns = router.urls
