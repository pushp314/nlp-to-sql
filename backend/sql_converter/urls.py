from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    DatabaseConnectionViewSet,
    QueryViewSet,
    health_check,
    list_local_models,
)

router = DefaultRouter()
router.register(r"queries", QueryViewSet)
router.register(r"connections", DatabaseConnectionViewSet)

urlpatterns = [
    path("health/", health_check, name="health-check"),
    path("models/", list_local_models, name="local-models"),
    path("", include(router.urls)),
]
