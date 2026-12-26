from django.urls import path

from . import views

urlpatterns = [
    path("", views.map_page, name="map"),
    path("api/route", views.route, name="route"),
    path("api/health", views.health, name="health"),
]
