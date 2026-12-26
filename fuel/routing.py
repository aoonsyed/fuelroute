"""One request to a free OSRM routing server, remembered for a day."""

import logging
from dataclasses import dataclass

import requests
from django.conf import settings
from django.core.cache import cache

from .errors import FuelError, RoutingError
from .geo import Point, decode_polyline, distance

logger = logging.getLogger("fuel")
METERS_PER_MILE = 1609.344
DAY = 24 * 3600
_session = requests.Session()  # keeps the connection open, which saves time on the next request


@dataclass(frozen=True, slots=True)
class Route:
    miles: float
    hours: float
    points: list[Point]

    def samples(self, step: float = 1.0) -> list[tuple[float, Point]]:
        """(mile, point) about every `step` miles, always with the first and last point."""
        marks, total = [0.0], 0.0
        for before, after in zip(self.points, self.points[1:], strict=False):
            total += distance(before, after)
            marks.append(total)
        scale = self.miles / total if total else 1.0  # the drawn line is slightly shorter than the road
        result = [(0.0, self.points[0])]
        for index in range(1, len(self.points)):
            here, there = marks[index - 1] * scale, marks[index] * scale
            if there - result[-1][0] < step and index < len(self.points) - 1:
                continue
            # A long straight piece of road has no points of its own, so fill it in.
            pieces = max(1, round((there - here) / step))
            (lat1, lon1), (lat2, lon2) = self.points[index - 1], self.points[index]
            for piece in range(1, pieces + 1):
                part = piece / pieces
                result.append(
                    (here + part * (there - here), (lat1 + part * (lat2 - lat1), lon1 + part * (lon2 - lon1)))
                )
        return result


def get_route(start: Point, finish: Point) -> tuple[Route, int]:
    """The driving route, and how many network calls it took (normally 1, or 0 when remembered)."""
    key = "route:{:.4f},{:.4f};{:.4f},{:.4f}".format(*start, *finish)
    if route := cache.get(key):
        return route, 0
    calls = 0
    for base in settings.ROUTING_URLS:
        calls += 1
        try:
            route = _ask(base, start, finish)
        except (requests.RequestException, ValueError, KeyError, IndexError) as exc:
            logger.warning("Routing server %s failed: %s", base, type(exc).__name__)
            continue
        cache.set(key, route, DAY)
        return route, calls
    raise RoutingError("The routing service is not available now. Please try again in a minute.")


def _ask(base: str, start: Point, finish: Point) -> Route:
    # overview=full on purpose: the "simplified" line cuts corners by many miles on long routes.
    response = _session.get(
        f"{base}/route/v1/driving/{start[1]:.6f},{start[0]:.6f};{finish[1]:.6f},{finish[0]:.6f}",
        params={"overview": "full", "geometries": "polyline6", "steps": "false", "alternatives": "false"},
        headers={"User-Agent": settings.HTTP_USER_AGENT},
        timeout=(4, 15),
    )
    body = response.json()
    if body.get("code") in ("NoRoute", "NoSegment"):
        raise FuelError("There is no road between these two places.")
    response.raise_for_status()
    route = body["routes"][0]
    points = decode_polyline(route["geometry"])
    return Route(route["distance"] / METERS_PER_MILE, route["duration"] / 3600, points)
