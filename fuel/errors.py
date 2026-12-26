from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_handler


class FuelError(Exception):
    """An error with a message that is safe and useful to show to the caller."""

    status = 422


class PlaceError(FuelError):
    status = 400


class RoutingError(FuelError):
    status = 502


def exception_handler(exc, context):
    if isinstance(exc, FuelError):
        return Response({"error": str(exc)}, status=exc.status)
    response = drf_handler(exc, context)
    if response is not None and isinstance(response.data, dict):
        if "detail" in response.data:
            response.data = {"error": str(response.data["detail"])}
        else:
            response.data = {"error": "Please check the request.", "fields": response.data}
    return response
