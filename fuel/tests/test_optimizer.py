import random
from math import inf

import pytest

from fuel.optimizer import OutOfRange, cheapest_plan


def cost_of(plan, prices, stop_cost=0.0):
    return sum(prices[p.index] * p.miles + stop_cost for p in plan)


def drive(plan, miles, trip, tank, start_range):
    """Follows the plan mile by mile and fails if the tank ever runs dry or overflows."""
    fuel, here = start_range, 0
    for purchase in plan:
        fuel -= miles[purchase.index] - here
        here = miles[purchase.index]
        assert fuel >= -1e-6
        fuel += purchase.miles
        assert fuel <= tank + 1e-6
    assert fuel - (trip - here) >= -1e-6


def brute_force(miles, prices, trip, tank, start_range, stop_cost):
    """Tries every whole number of miles in the tank at every station."""
    state = {start_range: 0.0}
    here = 0
    for mile, price in zip([*miles, trip], [*prices, None], strict=True):
        state = {fuel - (mile - here): cost for fuel, cost in state.items() if fuel >= mile - here}
        here = mile
        if price is not None:
            best = dict(state)
            for fuel, cost in state.items():
                for bought in range(1, tank - fuel + 1):
                    option = cost + stop_cost + bought * price
                    if option < best.get(fuel + bought, inf):
                        best[fuel + bought] = option
            state = best
    return min(state.values(), default=inf)


def test_matches_brute_force_on_random_roads():
    rng = random.Random(7)
    solved = 0
    for _ in range(5000):
        tank, trip = rng.randint(4, 12), rng.randint(5, 40)
        miles = sorted(rng.randint(0, trip) for _ in range(rng.randint(1, 12)))
        prices = [rng.randint(1, 9) for _ in miles]
        start_range, stop_cost = rng.choice([0, 0, rng.randint(0, tank)]), rng.choice([0, 1, 5, 20])
        best = brute_force(miles, prices, trip, tank, start_range, stop_cost)
        if best == inf:
            with pytest.raises(OutOfRange):
                cheapest_plan(miles, prices, trip, tank, start_range, stop_cost)
            continue
        plan = cheapest_plan(miles, prices, trip, tank, start_range, stop_cost)
        drive(plan, miles, trip, tank, start_range)
        assert cost_of(plan, prices, stop_cost) == pytest.approx(best)
        solved += 1
    assert solved > 1000


def test_buys_little_when_cheaper_fuel_is_ahead():
    plan = cheapest_plan([0, 100, 400], [0.4, 0.3, 0.5], trip=600, tank=500)
    assert [(p.index, p.miles) for p in plan] == [(0, 100), (1, 500)]


def test_an_extra_stop_must_pay_for_itself():
    miles, prices = [0, 100], [0.31, 0.30]
    assert len(cheapest_plan(miles, prices, 300, 500, stop_cost=0)) == 2
    assert len(cheapest_plan(miles, prices, 300, 500, stop_cost=5)) == 1


def test_no_stop_when_the_tank_is_enough():
    assert cheapest_plan([10], [0.3], trip=400, tank=500, start_range=500) == []


def test_says_where_the_fuel_runs_out():
    with pytest.raises(OutOfRange) as error:
        cheapest_plan([0, 300], [0.3, 0.3], trip=900, tank=500)
    assert error.value.mile == 300
