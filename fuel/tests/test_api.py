import pytest

URL = "/api/route"


def check_drivable(data, starting_gallons=0.0):
    fuel, here = starting_gallons, 0.0
    for stop in data["fuel_stops"]:
        fuel -= (stop["route_mile"] - here) / 10
        assert fuel > -0.05
        fuel += stop["gallons"]
        assert fuel < 50.05
        here = stop["route_mile"]
    assert fuel - (data["distance_miles"] - here) / 10 > -0.05


@pytest.mark.parametrize(
    ("start", "finish", "miles"),
    [("Chicago, IL", "Dallas, TX", 967.5), ("Los Angeles, CA", "New York, NY", 2794.3)],
)
def test_plans_a_real_trip(client, osrm, start, finish, miles):
    response = client.get(URL, {"start": start, "finish": finish})
    data = response.data
    assert response.status_code == 200
    assert data["distance_miles"] == miles
    early = data["fuel_to_reach_first_stop"] or {"gallons": 0, "cost": 0}
    check_drivable(data, early["gallons"])
    assert data["total_gallons_bought"] == pytest.approx(miles / 10, abs=0.1)
    assert data["total_fuel_cost"] == pytest.approx(
        early["cost"] + sum(stop["cost"] for stop in data["fuel_stops"])
    )
    assert len(osrm.urls) == 1
    kinds = [feature["properties"]["kind"] for feature in data["map"]["features"]]
    assert kinds == ["route"] + ["fuel_stop"] * len(data["fuel_stops"])


def test_the_same_trip_again_needs_no_call(client, osrm):
    trip = {"start": "Chicago, IL", "finish": "Dallas, TX"}
    assert client.get(URL, trip).data["performance"]["routing_api_calls"] == 1
    assert client.post(URL, trip, format="json").data["performance"]["routing_api_calls"] == 0
    assert len(osrm.urls) == 1


def test_the_second_server_steps_in(client, osrm, settings):
    osrm.down = {settings.ROUTING_URLS[0]}
    data = client.get(URL, {"start": "Chicago, IL", "finish": "Dallas, TX"}).data
    assert data["performance"]["routing_api_calls"] == 2
    osrm.down = set(settings.ROUTING_URLS)
    response = client.get(URL, {"start": "Boise, ID", "finish": "Reno, NV"})
    assert response.status_code == 502
    assert "routing service" in response.data["error"]


def test_a_full_tank_can_make_a_short_trip_without_stops(client, osrm):
    trip = {"start": "Tulsa, OK", "finish": "Dallas, TX"}
    assert client.get(URL, {**trip, "starting_gallons": 50}).data["fuel_stops"] == []
    assert client.get(URL, trip).data["total_fuel_cost"] > 0


def test_cheaper_plans_cost_more_stops(client, osrm):
    trip = {"start": "Los Angeles, CA", "finish": "New York, NY"}
    cheapest = client.get(URL, {**trip, "stop_cost": 0}).data
    fewer = client.get(URL, {**trip, "stop_cost": 50}).data
    assert cheapest["total_fuel_cost"] <= fewer["total_fuel_cost"]
    assert len(cheapest["fuel_stops"]) >= len(fewer["fuel_stops"])


def test_map_url_opens_the_same_trip(client, osrm):
    data = client.get(URL, {"start": "Chicago, IL", "finish": "Dallas, TX"}).data
    assert data["map_url"].startswith("http://testserver/?start=Chicago%2C+IL&finish=Dallas%2C+TX")
    page = client.get(data["map_url"])
    assert page.status_code == 200
    assert page["Referrer-Policy"] == "strict-origin-when-cross-origin"


@pytest.mark.parametrize(
    ("trip", "status"),
    [
        ({}, 400),
        ({"start": "Chicago, IL"}, 400),
        ({"start": "Chicago, IL", "finish": "43.65,-79.38"}, 400),
        ({"start": "Chicago, IL", "finish": "Dallas, TX", "starting_gallons": 60}, 400),
        ({"start": "Chicago, IL", "finish": "Dallas, TX", "starting_gallons": "nan"}, 400),
    ],
)
def test_bad_requests_are_explained(client, osrm, trip, status):
    response = client.get(URL, trip)
    assert response.status_code == status
    assert response.data["error"]
    assert osrm.urls == []


def test_no_road(client, osrm):
    osrm.code = "NoRoute"
    response = client.get(URL, {"start": "Honolulu, HI", "finish": "Dallas, TX"})
    assert response.status_code == 422
    assert "no road" in response.data["error"]


def test_empty_country_is_reported_not_guessed(client, osrm):
    # A straight line from Seattle to Anchorage has no US stations for far more than 500 miles.
    response = client.get(URL, {"start": "Seattle, WA", "finish": "Anchorage, AK"})
    assert response.status_code == 422
    assert "500 miles" in response.data["error"]


def test_fuel_to_reach_the_first_stop_is_paid_for(client, osrm):
    # The price list has no station near Los Angeles.
    trip = {"start": "Los Angeles, CA", "finish": "New York, NY"}
    data = client.get(URL, trip).data
    first, early = data["fuel_stops"][0], data["fuel_to_reach_first_stop"]
    assert early["gallons"] == pytest.approx(first["route_mile"] / 10, abs=0.02)
    assert early["price_per_gallon"] == first["price_per_gallon"]
    assert client.get(URL, {**trip, "starting_gallons": 50}).data["fuel_to_reach_first_stop"] is None
