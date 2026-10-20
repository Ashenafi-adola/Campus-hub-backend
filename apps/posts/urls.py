from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("posts", views.PostViewSet, basename="post")
router.register("polls", views.PollOptionViewSet, basename="poll")
router.register("bookmarks", views.SavedPostViewSet, basename="bookmark")

urlpatterns = [path("", include(router.urls))]
