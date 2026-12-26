import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from fuel import routing
from fuel.geo import decode_polyline, distance

from .real_routes import CHICAGO_DALLAS, LOS_ANGELES_NEW_YORK

METERS = routing.METERS_PER_MILE


@pytest.fixture(autouse=True)
def clean_cache():
    cache.clear()


@pytest.fixture
def client():
    return APIClient()


class Answer:
    def __init__(self, body, status=200):
        self.body, self.status_code = body, status

    def json(self):
        return self.body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise routing.requests.HTTPError(str(self.status_code))


def encode(points, precision=6):
    text, last = "", (0, 0)
    for lat, lon in points:
        now = (round(lat * 10**precision), round(lon * 10**precision))
        for value in (now[0] - last[0], now[1] - last[1]):
            value = ~(value << 1) if value < 0 else value << 1
            while value >= 0x20:
                text += chr((0x20 | (value & 0x1F)) + 63)
                value >>= 5
            text += chr(value + 63)
        last = now
    return text


@pytest.fixture
def osrm(monkeypatch):
    """Stands in for the routing server: real routes where recorded, a straight road otherwise."""

    class Server:
        urls: list[str] = []
        down: set[str] = set()
        code = "Ok"

        def get(self, url, **kwargs):
            self.urls.append(url)
            if any(url.startswith(base) for base in self.down):
                raise routing.requests.ConnectionError("down")
            if self.code != "Ok":
                return Answer({"code": self.code}, 400)
            pairs = [pair.split(",") for pair in url.rsplit("/", 1)[1].split(";")]
            ends = [(float(lat), float(lon)) for lon, lat in pairs]
            for record in (CHICAGO_DALLAS, LOS_ANGELES_NEW_YORK):
                points = decode_polyline(record["geometry"], 5)
                if distance(points[0], ends[0]) < 15 and distance(points[-1], ends[1]) < 15:
                    return Answer({"code": "Ok", "routes": [{**record, "geometry": encode(points)}]})
            miles = distance(*ends)
            straight = {"distance": miles * METERS, "duration": miles * 60, "geometry": encode(ends)}
            return Answer({"code": "Ok", "routes": [straight]})

    server = Server()
    server.urls, server.down = [], set()
    monkeypatch.setattr(routing, "_session", server)
    return server
