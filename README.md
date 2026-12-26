# Fuel Route API

Give it a start and a finish in the USA. It returns the driving route, the cheapest places to fuel up on the way,
the total fuel cost, and a map. Django 6.1, no database, no API keys.

```
GET /api/route?start=Los Angeles, CA&finish=New York, NY
```

```jsonc
{
  "map_url": "https://.../?start=...&finish=...",   // open it to see the map
  "distance_miles": 2794.3,
  "total_fuel_cost": 870.57,
  "fuel_stops": [
    { "stop": 1, "name": "MAVERIK COUNTRY STORE #628", "city": "Las Vegas", "state": "NV", "route_mile": 253.1,
      "price_per_gallon": 3.356, "gallons": 41.54, "cost": 139.41, ... },
    ...
  ],
  "map": { "type": "FeatureCollection", ... },      // the same map as GeoJSON
  "performance": { "routing_api_calls": 1, "address_search_calls": 0, "route_ms": ..., "planning_ms": ... }
}
```

The numbers above come from a simplified copy of the route, so a live answer can differ a little.

## Run it

Needs Python 3.12 or newer.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows Git Bash: source .venv/Scripts/activate
pip install -r requirements.txt
python manage.py runserver
```

Open <http://127.0.0.1:8000> for the map, or import `postman/fuel-route.postman_collection.json` into Postman.
Tests: `pip install -r requirements-dev.txt`, then `pytest`. Hosting: see [DEPLOY.md](DEPLOY.md).

## Request

`GET` with a query string or `POST` with JSON.

| Field | Meaning |
| --- | --- |
| `start`, `finish` | City and state, ZIP code, `latitude,longitude`, or a street address |
| `starting_gallons` | Fuel in the tank when leaving, 0 to 50. Default 0, so the total pays for the whole trip |
| `stop_cost` | Dollars an extra stop must save to be worth it. Default 10. Use 0 for the lowest possible fuel bill |

Errors always look like `{"error": "..."}`: 400 for a bad request, 422 when the trip cannot be done, 502 when routing is down.

## How it stays fast

* **One external call per trip**, to the free OSRM routing server. None when the trip was asked before.
  A second free server is called only if the first one fails.
* **Cities, ZIP codes and coordinates are found locally**, from open place data in the repo. Only a street address
  needs one extra call.
* **The price list is cleaned once**, by `python manage.py build_data`, and not on every request.
* Finding stations and planning takes under 0.1 seconds for a coast to coast route. The rest is waiting for OSRM.

## How the stops are chosen

1. Walk the route mile by mile and collect the stations within 10 miles of it, using a grid so only nearby ones are checked.
   If that leaves a gap longer than 500 miles, look within 25 and then 50 miles.
2. Find the cheapest plan with dynamic programming ([`fuel/optimizer.py`](fuel/optimizer.py)). It is exact, not a guess:
   in a cheapest plan you either arrive at a cheaper station with an empty tank or leave the current one with a full tank,
   so only two values per station are needed. The tests compare it with brute force on thousands of random roads.

## Decisions worth knowing

* **Station positions are town positions.** The price list has no coordinates, and most addresses are highway exits
  such as "I-44, EXIT 283", which address search cannot place. So `miles_from_route` is approximate and the detour is not
  added to the distance.
* **Repeated stations.** Many station IDs appear several times with different prices and no date. The middle price is used
  (the higher of two), so one odd entry cannot make a station look cheap, and the price is always one from the list.
* **Canadian rows are left out**, because trips are inside the USA.
* **No station near the start.** The list has none around Los Angeles, for example. The fuel to reach the first stop is then
  charged at that stop's price and shown as `fuel_to_reach_first_stop`.
* **An extra stop must save $10.** Pure price chasing gives plans with many stops that save a few cents each.
  `stop_cost=0` turns this off.
* **The routing servers are free public ones** without an uptime promise. Set `ROUTING_URLS` to use your own.

## Code map

| File | Job |
| --- | --- |
| `fuel/views.py`, `serializers.py` | The API and input checks |
| `fuel/planner.py` | Puts the steps together and builds the answer |
| `fuel/places.py` | Text to coordinates |
| `fuel/routing.py` | The one external call, cache and backup server |
| `fuel/stations.py`, `geo.py` | Stations near the route |
| `fuel/optimizer.py` | The cheapest plan |
| `fuel/management/commands/build_data.py` | Cleans the CSV and adds positions |

Routes by [OSRM](https://project-osrm.org), map and address data © [OpenStreetMap](https://www.openstreetmap.org/copyright)
contributors, towns from [GeoNames](https://www.geonames.org) (CC BY 4.0).
