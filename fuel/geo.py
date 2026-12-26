"""Small geometry helpers. Points are (latitude, longitude), distances are miles."""

from collections import defaultdict
from collections.abc import Iterable, Iterator
from math import asin, cos, radians, sin, sqrt

Point = tuple[float, float]
EARTH_DIAMETER_MILES = 7917.6
MILES_PER_DEGREE = 69.0


def distance(a: Point, b: Point) -> float:
    lat1, lat2 = radians(a[0]), radians(b[0])
    half = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin(radians(b[1] - a[1]) / 2) ** 2
    return EARTH_DIAMETER_MILES * asin(sqrt(half))


def decode_polyline(text: str, precision: int = 6) -> list[Point]:
    """Google's encoded polyline format, which routing servers use to keep answers small."""
    factor = 10**precision
    points: list[Point] = []
    lat = lon = value = shift = 0
    is_lat = True
    for char in text:
        chunk = ord(char) - 63
        value |= (chunk & 0x1F) << shift
        shift += 5
        if chunk >= 0x20:
            continue
        delta = ~(value >> 1) if value & 1 else value >> 1
        if is_lat:
            lat += delta
        else:
            lon += delta
            points.append((lat / factor, lon / factor))
        is_lat = not is_lat
        value = shift = 0
    return points


class Grid[T]:
    """Items sorted into map squares, so a nearby search looks at a few items and not at all of them."""

    def __init__(self, items: Iterable[tuple[Point, T]], cell: float = 0.5):
        self.cell = cell
        self.squares: dict[tuple[int, int], list[tuple[Point, T]]] = defaultdict(list)
        for point, item in items:
            self.squares[self._square(point)].append((point, item))

    def _square(self, point: Point) -> tuple[int, int]:
        return int(point[0] // self.cell), int(point[1] // self.cell)

    def near(self, point: Point, miles: float) -> Iterator[tuple[float, T]]:
        rows = miles / MILES_PER_DEGREE
        columns = rows / max(0.1, cos(radians(point[0])))
        top, left = self._square((point[0] - rows, point[1] - columns))
        bottom, right = self._square((point[0] + rows, point[1] + columns))
        for row in range(top, bottom + 1):
            for column in range(left, right + 1):
                for place, item in self.squares.get((row, column), ()):
                    # Cheap check on latitude first: it rules out most items without trigonometry.
                    if abs(place[0] - point[0]) <= rows:
                        away = distance(point, place)
                        if away <= miles:
                            yield away, item

    def nearest(self, point: Point, limit: float = 400) -> tuple[float, T] | None:
        reach = 25.0
        while reach <= limit:
            found = min(self.near(point, reach), key=lambda pair: pair[0], default=None)
            if found:
                return found
            reach *= 2
        return None
