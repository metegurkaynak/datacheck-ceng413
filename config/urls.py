from django.urls import include, path
from core import views

urlpatterns = [
    path("healthz", views.health, name="health"),
    path("readyz", views.ready, name="ready"),
    path("", include("core.urls")),
]
