from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("communities", views.CommunityViewSet, basename="communities")
router.register("categories", views.CategoryViewSet, basename="categories")

urlpatterns = [
    path("", include(router.urls)),
]
