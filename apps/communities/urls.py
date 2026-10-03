from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("communities", views.CommunityViewSet, basename="communities")

urlpatterns = [
    path("", include(router.urls)),
]
