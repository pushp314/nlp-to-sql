from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    DatabaseConnectionViewSet,
    QueryViewSet,
    design_schema_draft,
    health_check,
    list_local_models,
    validate_schema_design,
)

router = DefaultRouter()
router.register(r"queries", QueryViewSet)
router.register(r"connections", DatabaseConnectionViewSet)

urlpatterns = [
    path("health/", health_check, name="health-check"),
    path("models/", list_local_models, name="local-models"),
    path("schema-design/draft/", design_schema_draft, name="schema-design-draft"),
    path("schema-design/validate/", validate_schema_design, name="schema-design-validate"),
    path("", include(router.urls)),
]
