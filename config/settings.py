"""Django settings. The API is stateless, so there is no database, session or login."""

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env_list(name: str, default: str) -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
# Nothing is signed with this key (no sessions, cookies or tokens), so a random one is safe.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or secrets.token_urlsafe(50)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", ".vercel.app,localhost,127.0.0.1")

INSTALLED_APPS = ["rest_framework", "fuel"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.common.CommonMiddleware",
]
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {}
USE_TZ = True
# Vercel ends HTTPS before the request reaches Django; this keeps map_url on https.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# OpenStreetMap refuses map tiles to pages that hide where they come from.
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "OPTIONS": {"MAX_ENTRIES": 500},
    }
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "UNAUTHENTICATED_USER": None,
    "EXCEPTION_HANDLER": "fuel.errors.exception_handler",
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {
        "fuel": {"handlers": ["console"], "level": "INFO"},
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
    },
}

# Free routing servers, no key needed. The second is only called when the first one fails.
ROUTING_URLS = env_list(
    "ROUTING_URLS", "https://router.project-osrm.org,https://routing.openstreetmap.de/routed-car"
)
# Only called when a start or finish is a street address instead of a city, ZIP code or coordinates.
NOMINATIM_URL = os.environ.get("NOMINATIM_URL", "https://nominatim.openstreetmap.org")
HTTP_USER_AGENT = os.environ.get("HTTP_USER_AGENT", "FuelRoute/1.0 (fuel stop planning demo)")

# The vehicle and the planning rules.
RANGE_MILES = 500
MILES_PER_GALLON = 10
# An extra stop must save at least this many dollars, which stands for the
# driver's time. It is not part of the reported fuel cost.
STOP_COST_USD = 10.0
# Stations are matched within the first distance; the wider ones are only for empty areas.
CORRIDOR_MILES = (10, 25, 50)
