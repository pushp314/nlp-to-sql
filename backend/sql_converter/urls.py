from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import QueryViewSet, DatabaseConnectionViewSet

router = DefaultRouter()
router.register(r'queries', QueryViewSet)
router.register(r'connections', DatabaseConnectionViewSet)

urlpatterns = [
    path('', include(router.urls)),
]