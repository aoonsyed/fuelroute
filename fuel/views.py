from urllib.parse import urlencode

from django.shortcuts import render
from django.urls import reverse
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .planner import plan_trip
from .serializers import TripSerializer


@api_view(["GET", "POST"])
def route(request):
    """Cheapest fuel stops for a trip. GET with a query string, or POST with JSON."""
    form = TripSerializer(data=request.query_params if request.method == "GET" else request.data)
    form.is_valid(raise_exception=True)
    trip = form.validated_data
    result = plan_trip(**trip)
    query = urlencode({key: value for key, value in trip.items() if value not in (None, 0)})
    return Response({"map_url": request.build_absolute_uri(f"{reverse('map')}?{query}"), **result})


@api_view(["GET"])
def health(request):
    return Response({"status": "ok"})


def map_page(request):
    return render(request, "fuel/map.html")
