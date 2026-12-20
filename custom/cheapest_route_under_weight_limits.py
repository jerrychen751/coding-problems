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
