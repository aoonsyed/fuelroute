import csv
from collections import defaultdict

from django.conf import settings

from fuel.places import STATES
from fuel.routing import Route
from fuel.stations import DATA, along_route, stations


def test_every_us_station_in_the_price_list_is_used_with_a_real_price():
    prices = defaultdict(set)
    path = settings.BASE_DIR / "source" / "fuel-prices-for-be-assessment.csv"
    with open(path, encoding="utf-8-sig") as file:
        for row in csv.DictReader(file):
            if row["State"].strip() in STATES:
                prices[row["OPIS Truckstop ID"]].add(round(float(row["Retail Price"]), 3))
    with open(DATA, encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert {row["id"] for row in rows} == set(prices)
    assert all(float(row["price"]) in prices[row["id"]] for row in rows)


def test_finds_the_same_stations_as_checking_every_one():
    from fuel.geo import distance
    from fuel.places import find_place

    line = [find_place(name)[0].point for name in ("Tulsa, OK", "Joplin, MO")]
    samples = Route(distance(*line), 2, line).samples()
    everything = {s.id for square in stations().squares.values() for _, s in square
                  if min(distance(s.point, point) for _, point in samples) <= 10}  # fmt: skip
    assert {item.station.id for item in along_route(samples, 10)} == everything
    assert len(everything) > 10


def test_long_straight_roads_are_sampled_every_mile():
    samples = Route(300, 5, [(40.0, -100.0), (40.0, -94.3)]).samples()
    gaps = [b[0] - a[0] for a, b in zip(samples, samples[1:], strict=False)]
    assert max(gaps) < 1.01
    assert samples[-1][0] == 300
