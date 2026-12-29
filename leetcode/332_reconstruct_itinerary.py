from collections import defaultdict

class Solution:
    def findItinerary(self, tickets: list[list[str]]) -> list[str]:
        # Sort in alphabetical order; must use all tickets exactly once
        # May be cycles, may be multiple tickets w/ same src or dest airport
        # Euler trail; if in is -1 and out is +1 then JFK is always +1 and final dest is always -1
        graph = defaultdict(dict) # src -> {dest: ct, ...}
        for src, dest in tickets:
            if dest not in graph[src]:
                graph[src][dest] = 1
            else:
                graph[src][dest] += 1
        
        stack = ["JFK"]
        res = []
        while stack:
            curr = stack[-1]
            if graph[curr]:
                # There are outgoing edges remaining, so try to consume those instead
                nxt = min(graph[curr])
                graph[curr][nxt] -= 1
                if graph[curr][nxt] == 0:
                    del graph[curr][nxt]
                stack.append(nxt)
            else:
                # curr (end of stack) is guaranteed to be taken here since there's no other choice
                res.append(stack.pop())
        
        return res[::-1]
