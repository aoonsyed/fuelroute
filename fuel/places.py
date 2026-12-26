"""Turns "Chicago, IL", "60601" or "41.88,-87.63" into coordinates without any network call.

Only a street address needs the internet, and that costs one extra request.
"""

import csv
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import requests
from django.conf import settings
from django.core.cache import cache

from .errors import PlaceError, RoutingError
from .geo import Grid, Point

DATA = Path(__file__).parent / "data"
DAY = 24 * 3600

STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}  # fmt: skip
STATE_CODES = {name.lower(): code for code, name in STATES.items()}
SHORT_FORMS = {
    "st": "saint", "ste": "sainte", "ft": "fort", "mt": "mount", "twp": "township", "n": "north",
    "s": "south", "e": "east", "w": "west", "hts": "heights", "spgs": "springs", "jct": "junction",
}  # fmt: skip


@dataclass(frozen=True, slots=True)
class Place:
    name: str
    point: Point


def place_key(name: str) -> str:
    """One spelling for "St. Louis", "Saint Louis" and "ST LOUIS"."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    words = re.findall(r"[a-z0-9]+", plain.replace("'", ""))
    return "".join(SHORT_FORMS.get(word, word) for word in words)


class Gazetteer:
    def __init__(self) -> None:
        self.cities: dict[tuple[str, str], Place] = {}
        self.largest: dict[str, tuple[int, Place]] = {}
        self.zips: dict[str, Place] = {}
        with open(DATA / "places.csv", encoding="utf-8", newline="") as file:
            for key, name, state, lat, lon, people in csv.reader(file):
                place = Place(f"{name}, {state}", (float(lat), float(lon)))
                self.cities[key, state] = place
                if int(people) >= self.largest.get(key, (0, None))[0]:
                    self.largest[key] = (int(people), place)
        with open(DATA / "zips.csv", encoding="utf-8", newline="") as file:
            for code, city, state, lat, lon in csv.reader(file):
                self.zips[code] = Place(f"{city}, {state} {code}", (float(lat), float(lon)))
        # Neighbours in Canada and Mexico are only here to tell which side of the border a point is on.
        with open(DATA / "border_places.csv", encoding="utf-8", newline="") as file:
            abroad = [((float(lat), float(lon)), None) for lat, lon in csv.reader(file)]
        self.nearby = Grid([(place.point, place) for place in self.cities.values()] + abroad)


@lru_cache(maxsize=1)
def gazetteer() -> Gazetteer:
    return Gazetteer()


def _from_coordinates(text: str) -> Place | None:
    match = re.fullmatch(r"\(?\s*(-?\d{1,3}(?:\.\d+)?)\s*[, ]\s*(-?\d{1,3}(?:\.\d+)?)\s*\)?", text)
    if not match:
        return None
    point = float(match[1]), float(match[2])
    if abs(point[0]) > 90 or abs(point[1]) > 180:
        raise PlaceError(f'"{text}" is not a valid latitude, longitude pair.')
    found = gazetteer().nearby.nearest(point, limit=200)
    if not found or found[1] is None:
        raise PlaceError(f'"{text}" is not in the USA. Use latitude, longitude, for example 41.88,-87.63.')
    return Place(f"Near {found[1].name}", point)


def _from_city(text: str) -> Place | None:
    parts = [part.strip() for part in text.split(",") if part.strip()]
    if len(parts) == 1:
        words = text.split()
        for size in (1, 2, 3):  # "Chicago IL", "Reno Nevada", "Fargo North Dakota"
            tail = " ".join(words[-size:])
            state = _state(tail)
            if state and len(words) > size:
                place = gazetteer().cities.get((place_key(" ".join(words[:-size])), state))
                if place:
                    return place
        found = gazetteer().largest.get(place_key(text))
        return found[1] if found else None
    if len(parts) == 2:
        state = _state(re.sub(r"\s+\d{5}(-\d{4})?$", "", parts[1]))
        if state:
            return gazetteer().cities.get((place_key(parts[0]), state))
    return None


def _state(text: str) -> str | None:
    text = text.strip().strip(".")
    return text.upper() if text.upper() in STATES else STATE_CODES.get(text.lower())


def _from_address(text: str) -> Place:
    key = "address:" + "-".join(re.findall(r"\w+", text.lower()))
    place = cache.get(key)
    if place is None:
        try:
            response = requests.get(
                f"{settings.NOMINATIM_URL}/search",
                params={"q": text, "format": "jsonv2", "countrycodes": "us", "limit": 1},
                headers={"User-Agent": settings.HTTP_USER_AGENT},
                timeout=10,
            )
            response.raise_for_status()
            results = response.json()
        except (requests.RequestException, ValueError) as exc:
            raise RoutingError(
                "Address search is not available now. Use a city, ZIP code or coordinates."
            ) from exc
        if not results:
            raise PlaceError(
                f'"{text}" was not found in the USA. Try "City, State", for example "Chicago, IL".'
            )
        place = Place(results[0]["display_name"], (float(results[0]["lat"]), float(results[0]["lon"])))
        cache.set(key, place, DAY)
    return place


def find_place(text: str) -> tuple[Place, int]:
    """The place, and how many network calls it took (0 or 1)."""
    text = re.sub(r",?\s*(USA|U\.S\.A\.|United States( of America)?)\s*$", "", text.strip(), flags=re.I)
    if place := _from_coordinates(text):
        return place, 0
    if re.fullmatch(r"\d{5}(-\d{4})?", text):
        if place := gazetteer().zips.get(text[:5]):
            return place, 0
        raise PlaceError(f'ZIP code "{text}" was not found.')
    if place := _from_city(text):
        return place, 0
    return _from_address(text), 1
