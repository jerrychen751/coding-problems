from collections import defaultdict, deque
from typing import List

class Solution:
    def calcEquation(self, equations: List[List[str]], values: List[float], queries: List[List[str]]) -> List[float]:
        '''
        equations contains pairs of variables; equations + values forms sets of division
        we want to evaluate queries; if answer cannot be determined return -1.0

        a/b = 1
        b/c = 2
        if find [a, c] then take a/b * b/c so multiply edges? because there's only one num/denom we just find path of neighbors (only neighbors may be multiply can't randomly multiple a/b * c/d without b/c intermediate)
        '''
        res = []
        # Form a graph using equations w/ values as edge weights
        # O(V + E)
        graph = defaultdict(list)
        for eq, weight in zip(equations, values):
            u, v = eq
            graph[u].append((v, weight))
            graph[v].append((u, 1 / weight))
        
        # Walk with BFS to obtain query results
        for src, dest in queries:
            # Def not achievable
            if src not in graph or dest not in graph:
                res.append(-1.0)
                continue

            # Run BFS
            # O(k * (E + V))
            queue = deque([(src, 1)])
            seen = set()
            found = False
            while queue:
                node, val = queue.popleft()
                if node in seen:
                    continue
                seen.add(node)
                if node == dest:
                    res.append(val)
                    found = True
                    break
                for neighbor, weight in graph[node]:
                    if neighbor in seen:
                        continue
                    queue.append((neighbor, val * weight))
            
            # Exhausted queue
            if not found:
                res.append(-1.0)
        
        return res
