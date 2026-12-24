from collections import deque, defaultdict

class Solution:
    def numBusesToDestination(self, routes: list[list[int]], source: int, target: int) -> int:
        if source == target:
            return 0

        # Multi-source BFS; start w/ multiple BFS candidates
        n = len(routes)
        queue = deque()
        explored = [False] * n # whether a route has been explored already
        stops_seen = set() # also saves time; if a bus stop has been seen already no need to explore routes

        buses = 1
        bus_to_route = defaultdict(list) # bus stop -> [routes containing bus stop]

        for route_idx, route in enumerate(routes):
            for stop in route:
                bus_to_route[stop].append(route_idx)
        
        for route_idx in bus_to_route[source]:
            queue.append(route_idx)
            explored[route_idx] = True

        while queue:
            for _ in range(len(queue)):
                route = queue.popleft()

                # Explore the route fully and mark it as explored
                for stop in routes[route]:
                    # Never explore the routes from same stop twice
                    if stop in stops_seen:
                        continue
                    stops_seen.add(stop)

                    # Stop since at this route we've found the target
                    if stop == target:
                        return buses

                    # Otherwise consider all of the other routes we may get on from here
                    for next_route in bus_to_route[stop]:
                        if explored[next_route]:
                            continue
                        explored[next_route] = True
                        queue.append(next_route)

            buses += 1
        
        return -1
