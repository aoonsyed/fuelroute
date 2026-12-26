"""Finds the cheapest way to fuel along a route. Pure Python: no Django, no network.

Why this is exact and still fast: between two neighbouring stops of a cheapest plan, either the next
station is cheaper, so you arrive there with an empty tank, or it is not, so you leave the current one
with a full tank. (Otherwise moving some gallons from the dearer stop to the cheaper one would save
money.) So only two facts per station matter:

    full[i]   lowest cost to leave station i with a full tank
    empty[i]  lowest cost to arrive at station i with an empty tank

The start is treated as a station that filled the tank somewhere behind mile 0.
"""

from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from math import inf

EPSILON = 1e-6


@dataclass(frozen=True, slots=True)
class Purchase:
    index: int  # position in the list of stations
    miles: float  # miles of range bought


class OutOfRange(Exception):
    """The vehicle cannot get past `mile` on the stations given."""

    def __init__(self, mile: float):
        super().__init__(f"No reachable station after mile {mile:.0f}")
        self.mile = mile


def cheapest_plan(
    miles: Sequence[float],
    prices: Sequence[float],
    trip: float,
    tank: float,
    start_range: float = 0.0,
    stop_cost: float = 0.0,
) -> list[Purchase]:
    """`miles` must be sorted. `prices` and `stop_cost` share one unit: dollars per mile and dollars."""
    # Node 0 is the start, the last node is the finish.
    at = [start_range - tank, *miles, trip]
    price = [inf, *prices, -inf]
    finish = len(at) - 1
    full = [inf] * len(at)
    empty = [inf] * len(at)
    came_full: list[tuple[int, bool]] = [(0, False)] * len(at)
    came_empty: list[tuple[int, int | None]] = [(0, None)] * len(at)
    full[0] = 0.0

    if start_range >= trip:
        return []
    _check_range(at, trip, tank)

    for i in range(1, finish):
        first = bisect_left(at, at[i] - tank - EPSILON)
        # Arrive from a station that filled the tank: only the miles driven are missing.
        best, source = min(
            ((full[k] + price[i] * (at[i] - at[k]), k) for k in range(first, i)), default=(inf, 0)
        )
        from_empty = empty[i] + price[i] * tank
        full[i], came_full[i] = (
            (from_empty + stop_cost, (i, True)) if from_empty < best else (best + stop_cost, (source, False))
        )

        # Buy just enough here to reach a cheaper station, or the finish, with an empty tank.
        last = bisect_right(at, at[i] + tank + EPSILON, hi=len(at)) - 1
        arrival, arrival_from, k = inf, None, first
        for j in range(i + 1, last + 1):
            # Vehicles that filled at k arrive here with fuel left; it must not already reach past j.
            while k < i and at[k] + tank <= at[j] + EPSILON:
                cost = full[k] - price[i] * (at[k] + tank)
                if cost < arrival:
                    arrival, arrival_from = cost, k
                k += 1
            if price[j] >= price[i] and j != finish:
                continue
            option, origin = arrival + price[i] * at[j], arrival_from
            if empty[i] + price[i] * (at[j] - at[i]) < option:
                option, origin = empty[i] + price[i] * (at[j] - at[i]), None
            if option + stop_cost < empty[j]:
                empty[j] = option + stop_cost
                came_empty[j] = (i, origin)

    return _read_back(at, tank, finish, came_full, came_empty)


def _check_range(at: list[float], trip: float, tank: float) -> None:
    for here, following in zip(at, at[1:], strict=False):
        if following - here > tank + EPSILON:
            raise OutOfRange(min(here, trip))


def _read_back(at, tank, finish, came_full, came_empty) -> list[Purchase]:
    plan: list[Purchase] = []
    node, arrived_empty = finish, True
    while node != 0:
        if arrived_empty:
            # Fuel for node was bought at i, on top of what was left from a full tank at k (if any).
            i, k = came_empty[node]
            left = 0.0 if k is None else at[k] + tank - at[i]
            plan.append(Purchase(i - 1, at[node] - at[i] - left))
            node, arrived_empty = (i, True) if k is None else (k, False)
        else:
            k, was_empty = came_full[node]
            plan.append(Purchase(node - 1, tank if was_empty else at[node] - at[k]))
            node, arrived_empty = (node, True) if was_empty else (k, False)
    return [purchase for purchase in reversed(plan) if purchase.miles > EPSILON]
