"""Puts the pieces together: places, route, stations, cheapest plan, answer."""

import time

from django.conf import settings

from .errors import FuelError
from .optimizer import OutOfRange, Purchase, cheapest_plan
from .places import find_place
from .routing import Route, get_route
from .stations import RouteStation, along_route

MAX_LINE_POINTS = 4000


def plan_trip(start: str, finish: str, starting_gallons: float = 0.0, stop_cost: float | None = None) -> dict:
    began = time.perf_counter()
    origin, start_calls = find_place(start)
    destination, finish_calls = find_place(finish)
    route, routing_calls = get_route(origin.point, destination.point)
    routed = time.perf_counter()

    stop_cost = settings.STOP_COST_USD if stop_cost is None else stop_cost
    nearby, purchases, missing_miles = _choose_stops(route, starting_gallons, stop_cost)
    stops = [_stop(number, nearby[p.index], p) for number, p in enumerate(purchases, start=1)]
    head_start = _head_start(missing_miles, stops[0]) if missing_miles else None
    paid = [*stops, head_start] if head_start else stops
    done = time.perf_counter()

    return {
        "start": _place(origin),
        "finish": _place(destination),
        "distance_miles": round(route.miles, 1),
        "drive_hours": round(route.hours, 1),
        "total_fuel_cost": round(sum(item["cost"] for item in paid), 2),
        "total_gallons_bought": round(sum(item["gallons"] for item in paid), 2),
        "gallons_used": round(route.miles / settings.MILES_PER_GALLON, 2),
        "currency": "USD",
        "fuel_stops": stops,
        "fuel_to_reach_first_stop": head_start,
        "assumptions": {
            "range_miles": settings.RANGE_MILES,
            "miles_per_gallon": settings.MILES_PER_GALLON,
            "starting_gallons": starting_gallons,
            "stop_cost": stop_cost,
        },
        "map": _geojson(route, stops),
        "performance": {
            "routing_api_calls": routing_calls,
            "address_search_calls": start_calls + finish_calls,
            "route_ms": round((routed - began) * 1000),
            "planning_ms": round((done - routed) * 1000),
        },
    }


def _choose_stops(
    route: Route, starting_gallons: float, stop_cost: float
) -> tuple[list[RouteStation], list[Purchase], float]:
    """Stations near the route, what to buy where, and miles to the first one that the tank cannot cover."""
    samples = route.samples()
    mpg = settings.MILES_PER_GALLON
    problem = 0.0
    for corridor in settings.CORRIDOR_MILES:
        nearby = along_route(samples, corridor)
        start_range = starting_gallons * mpg
        missing = 0.0
        if nearby and start_range < min(nearby[0].mile, route.miles) <= settings.RANGE_MILES:
            missing = nearby[0].mile - start_range
        try:
            plan = cheapest_plan(
                miles=[item.mile for item in nearby],
                prices=[item.station.price / mpg for item in nearby],
                trip=route.miles,
                tank=settings.RANGE_MILES,
                start_range=start_range + missing,
                stop_cost=stop_cost,
            )
            return nearby, plan, missing
        except OutOfRange as exc:
            problem = exc.mile
    raise FuelError(
        f"No fuel station from the price list can be reached after mile {problem:.0f} of this route "
        f"with a range of {settings.RANGE_MILES} miles."
    )


def _head_start(miles: float, first_stop: dict) -> dict:
    """The price list has no station near the start, so the fuel to get to the first one is charged there."""
    gallons = round(miles / settings.MILES_PER_GALLON, 2)
    price = first_stop["price_per_gallon"]
    return {
        "gallons": gallons,
        "price_per_gallon": price,
        "cost": round(gallons * price, 2),
        "note": "The price list has no station near the start. Fuel to the first stop uses its price.",
    }


def _place(place) -> dict:
    return {"name": place.name, "lat": place.point[0], "lon": place.point[1]}


def _stop(number: int, item: RouteStation, purchase: Purchase) -> dict:
    station = item.station
    gallons = round(purchase.miles / settings.MILES_PER_GALLON, 2)
    return {
        "stop": number,
        "station_id": station.id,
        "name": station.name,
        "address": station.address,
        "city": station.city,
        "state": station.state,
        "lat": station.point[0],
        "lon": station.point[1],
        "route_mile": round(item.mile, 1),
        "miles_from_route": round(item.away, 1),
        "price_per_gallon": station.price,
        "gallons": gallons,
        "cost": round(gallons * station.price, 2),
    }


def _geojson(route: Route, stops: list[dict]) -> dict:
    points = route.points
    step = max(1, len(points) // MAX_LINE_POINTS)
    line = [*points[:-1:step], points[-1]]
    features = [
        {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [[round(lon, 5), round(lat, 5)] for lat, lon in line],
            },
            "properties": {"kind": "route"},
        }
    ]
    for stop in stops:
        properties = {key: value for key, value in stop.items() if key not in ("lat", "lon")}
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [stop["lon"], stop["lat"]]},
                "properties": {"kind": "fuel_stop", **properties},
            }
        )
    return {"type": "FeatureCollection", "features": features}
