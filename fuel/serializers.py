from django.conf import settings
from rest_framework import serializers

FULL_TANK = settings.RANGE_MILES / settings.MILES_PER_GALLON


class TripSerializer(serializers.Serializer):
    start = serializers.CharField(max_length=200)
    finish = serializers.CharField(max_length=200)
    starting_gallons = serializers.FloatField(required=False, default=0.0, min_value=0, max_value=FULL_TANK)
    stop_cost = serializers.FloatField(
        required=False, allow_null=True, default=None, min_value=0, max_value=1000
    )
