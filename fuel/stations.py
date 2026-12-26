"""The fuel stations from the CSV, and which of them lie along a route."""

import csv
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .geo import Grid, Point

DATA = Path(__file__).parent / "data" / "stations.csv"


@dataclass(frozen=True, slots=True)
class Station:
    id: int
    name: str
    address: str
    city: str
    state: str
    price: float
    point: Point


@dataclass(frozen=True, slots=True)
class RouteStation:
    station: Station
    mile: float  # where along the route
    away: float  # how far from the route, in a straight line


@lru_cache(maxsize=1)
def stations() -> Grid[Station]:
    with open(DATA, encoding="utf-8", newline="") as file:
        rows = [
            Station(
                int(row["id"]), row["name"], row["address"], row["city"], row["state"],
                float(row["price"]), (float(row["lat"]), float(row["lon"])),
            )
            for row in csv.DictReader(file)
        ]  # fmt: skip
    return Grid((station.point, station) for station in rows)


def along_route(samples: Sequence[tuple[float, Point]], corridor: float) -> list[RouteStation]:
    """Stations within `corridor` miles of the route, each at the mile where the route passes closest."""
    closest: dict[int, RouteStation] = {}
    for mile, point in samples:
        for away, station in stations().near(point, corridor):
            known = closest.get(station.id)
            if known is None or away < known.away:
                closest[station.id] = RouteStation(station, mile, away)

    # A driver fills up before leaving, so every station around the start counts as mile 0.
    for away, station in stations().near(samples[0][1], corridor):
        closest[station.id] = RouteStation(station, 0.0, away)
    return sorted(closest.values(), key=lambda item: (item.mile, item.station.price))
