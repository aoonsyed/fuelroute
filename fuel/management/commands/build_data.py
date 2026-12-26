"""Prepares the data files once, so a request never has to clean a CSV or look up a station.

pip install -r requirements-dev.txt
python manage.py build_data
"""

import csv
import statistics
from collections import defaultdict
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from fuel.geo import distance
from fuel.places import DATA, STATES, place_key

SOURCE = Path(settings.BASE_DIR) / "source" / "fuel-prices-for-be-assessment.csv"
# Two places with one name in one state: further apart than this, they are different places.
SAME_PLACE_MILES = 12


class Command(BaseCommand):
    help = "Builds places, ZIP codes and stations from the price list and open place data."

    def handle(self, *args, **options):
        import geonamescache
        import zipcodes

        towns, abroad = {}, []
        for city in geonamescache.GeonamesCache(min_city_population=500).get_cities().values():
            point = (round(city["latitude"], 5), round(city["longitude"], 5))
            if city["countrycode"] == "US" and city["admin1code"] in STATES:
                key = (place_key(city["name"]), city["admin1code"])
                if key not in towns or city["population"] > towns[key][2]:
                    towns[key] = (city["name"], point, city["population"])
            elif city["countrycode"] in ("CA", "MX") and city["population"] >= 1000:
                abroad.append(point)

        codes, postal = [], {}
        for row in zipcodes.list_all():
            if row["state"] not in STATES or not row["lat"]:
                continue
            point = (round(float(row["lat"]), 5), round(float(row["long"]), 5))
            codes.append((row["zip_code"], row["city"], row["state"], *point))
            for name in (row["city"], *row["acceptable_cities"]):
                postal.setdefault((place_key(name), row["state"]), (name, point))

        places = {key: (name, point, 0) for key, (name, point) in postal.items()}
        places.update(towns)
        # Truck stop addresses use postal names, so the postal place wins when two places share a name.
        station_points = {key: point for key, (_, point, _) in places.items()}
        for key, (_, point) in postal.items():
            if key in towns and distance(point, towns[key][1]) > SAME_PLACE_MILES:
                station_points[key] = point

        self._write(
            "places.csv", [(k, name, s, *p, people) for (k, s), (name, p, people) in sorted(places.items())]
        )
        self._write("zips.csv", sorted(codes))
        self._write("border_places.csv", sorted(abroad))
        self._stations(station_points)

    def _stations(self, points):
        reports = defaultdict(list)
        abroad = 0
        with open(SOURCE, encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file):
                row = {key: " ".join(value.split()) for key, value in row.items()}
                if row["State"] in STATES:
                    reports[int(row["OPIS Truckstop ID"])].append(row)
                else:
                    abroad += 1

        rows, unknown = [], []
        for number, group in sorted(reports.items()):
            first = group[0]
            point = points.get((place_key(first["City"]), first["State"]))
            if point is None:
                unknown.append(f"{first['City']}, {first['State']}")
                continue
            # Many stations are listed several times with different prices and no date. The middle one
            # (the higher of two) is a real price from the list that one odd entry cannot distort.
            price = statistics.median_high(float(row["Retail Price"]) for row in group)
            name = max((row["Truckstop Name"] for row in group), key=len)
            rows.append(
                (number, name, first["Address"], first["City"], first["State"], round(price, 3), *point)
            )
        self._write("stations.csv", rows, ("id", "name", "address", "city", "state", "price", "lat", "lon"))
        self.stdout.write(
            f"Skipped {abroad} rows outside the USA and {len(unknown)} unknown towns: {unknown}"
        )

    def _write(self, name, rows, header=None):
        with open(DATA / name, "w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file, lineterminator="\n")
            if header:
                writer.writerow(header)
            writer.writerows(rows)
        self.stdout.write(f"{name}: {len(rows)} rows")
