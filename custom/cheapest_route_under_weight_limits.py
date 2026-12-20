'''
Cheapest Route Under Weight Limits

A dispatch system routes trucks between fulfillment centers in different cities. The
cities are connected by two-way roads. Each road has a weight limit and a cost to drive
it, and a truck may use a road only if the truck's weight is at most the road's limit.

You are given the road network as a dictionary cities. Each key is a city name, and
cities[city] is a list of tuples (neighbor, limit, cost), one for each road that leaves
city: the road leads to neighbor, carries trucks weighing up to limit, and costs cost to
drive. Because roads are two-way, every road appears in the lists of both cities it
connects.

Given a truck's weight, a start city, and an end city, return the minimum total cost for
the truck to drive from start to end. If the truck cannot reach end, return infinity.

Example 1:

    Input: weight = 10, start = "Atlanta", end = "Denver", cities = {
        "Atlanta": [("Dallas", 20, 4), ("Chicago", 8, 1)],
        "Chicago": [("Atlanta", 8, 1), ("Denver", 30, 2)],
        "Dallas": [("Atlanta", 20, 4), ("Denver", 15, 5)],
        "Denver": [("Chicago", 30, 2), ("Dallas", 15, 5)]
    }
    Output: 9
    Explanation: The route through Chicago costs only 3, but the road from Atlanta to
    Chicago carries at most 8 and the truck weighs 10. The truck drives Atlanta to
    Dallas to Denver for a cost of 4 + 5 = 9.

Example 2:

    Input: weight = 5, start = "Atlanta", end = "Denver", cities = (the same network as
    Example 1)
    Output: 3
    Explanation: A truck weighing 5 fits on every road, so it takes the cheapest route,
    Atlanta to Chicago to Denver, for a cost of 1 + 2 = 3.

Example 3:

    Input: weight = 25, start = "Atlanta", end = "Denver", cities = (the same network as
    Example 1)
    Output: inf
    Explanation: Neither road out of Atlanta can carry a truck weighing 25, so Denver
    cannot be reached.

Constraints:

- 1 <= number of cities <= 10^4
- 0 <= number of roads <= 10^5
- weight > 0, and every limit > 0
- cost >= 0 for every road
- Every city, including start and end, is a key of cities.
- City names are unique.
'''

import heapq


def min_cost(weight: float, start: str, end: str, cities: dict) -> float:
    min_heap = []
    costs = {}
    finalized = set()
    for city in cities:
        costs[city] = float('inf')
    costs[start] = 0
    min_heap.append((0, start))
    while min_heap:
        c, city = heapq.heappop(min_heap)
        if city in finalized:
            continue
        finalized.add(city)
        for entry in cities[city]:
            neighbor, limit, cost = entry
            if weight > limit or neighbor in finalized:
                continue
            if cost + costs[city] < costs[neighbor]:
                costs[neighbor] = cost + costs[city]
                heapq.heappush(min_heap, (costs[neighbor], neighbor))

    return costs[end]
