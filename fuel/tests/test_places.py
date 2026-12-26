import pytest

from fuel import places
from fuel.errors import PlaceError
from fuel.geo import distance
from fuel.places import find_place

CHICAGO = (41.88, -87.63)


@pytest.mark.parametrize(
    "text",
    [
        "Chicago, IL",
        "chicago il",
        "Chicago, Illinois, USA",
        "Chicago",
        "60601",
        "41.88,-87.63",
        "Chicago, IL 60601",
    ],
)
def test_finds_chicago_without_the_internet(text):
    place, calls = find_place(text)
    assert calls == 0
    assert distance(place.point, CHICAGO) < 5


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("St. Louis, MO", "St. Louis, MO"),
        ("Saint Louis MO", "St. Louis, MO"),
        ("New York", "New York, NY"),
        ("New York, NY", None),
        ("Washington, DC", None),
        ("Fargo North Dakota", "Fargo, ND"),
        ("Portland, ME", "Portland, ME"),
    ],
)
def test_understands_different_spellings(text, name):
    place, calls = find_place(text)
    assert calls == 0
    assert name is None or place.name == name


@pytest.mark.parametrize("text", ["43.65,-79.38", "19.43,-99.13", "51.5,-0.12", "95,10", "00000"])
def test_rejects_places_outside_the_usa(text):
    with pytest.raises(PlaceError):
        find_place(text)


def test_a_street_address_costs_one_call_and_is_remembered(monkeypatch):
    class Found:
        def raise_for_status(self): ...

        def json(self):
            return [{"display_name": "233 South Wacker Drive, Chicago", "lat": "41.8788", "lon": "-87.6359"}]

    asked = []
    monkeypatch.setattr(
        places.requests, "get", lambda url, **kwargs: asked.append(kwargs["params"]) or Found()
    )
    find_place("233 S Wacker Dr, Chicago, IL")
    place, _ = find_place("233 S Wacker Dr, Chicago, IL")
    assert place.point == (41.8788, -87.6359)
    assert len(asked) == 1 and asked[0]["countrycodes"] == "us"
