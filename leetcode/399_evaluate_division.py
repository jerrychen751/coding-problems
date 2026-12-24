from collections import defaultdict, deque
from typing import List

class Solution1:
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


class UnionFind:
    def __init__(self) -> None:
        self.root = {}
        self.size = {}
        self.values = {} # variable -> multiplier on parent; variable = self.values[variable] * self.root[variable]
    
    # Return root/id of component which node belongs to
    # Also update root for path compression + express value in terms of root (base of component)
    def find(self, node: str) -> tuple[str, float]:
        if node not in self.root:
            self.root[node] = node
            self.size[node] = 1
            self.values[node] = 1
        if self.root[node] != node:
            self.root[node], mult = self.find(self.root[node])
            self.values[node] *= mult
        return self.root[node], self.values[node]
    
    # Modify state so that two components are joined, and update values based on condition
    # Return whether a union was performed or not
    # Condition: node1 / node2 = val
    # Invariant: node properly maintains multiplier to its root/parent
    def union(self, node1: str, node2: str, val: float) -> bool:
        r1, n1_val = self.find(node1)
        r2, n2_val = self.find(node2)
        if r1 == r2:
            return False

        # Guarantee that r2 is merging into r1
        if self.size[r1] < self.size[r2]:
            r1, r2 = r2, r1
            n1_val, n2_val = n2_val, n1_val
            val = 1 / val
        
        self.root[r2] = r1
        self.size[r1] += self.size[r2]
        del self.size[r2]
        self.values[r2] *= n1_val / (n2_val * val) # express r2 w.r.t. r1
        return True

class Solution2:
    def calcEquation(self, equations: List[List[str]], values: List[float], queries: List[List[str]]) -> List[float]:
        uf = UnionFind()
        for eq, val in zip(equations, values):
            u, v = eq
            uf.union(u, v, val)
        
        res = []
        for u, v in queries:
            if u not in uf.root or v not in uf.root:
                res.append(-1.0)
                continue
            u_root, u_val = uf.find(u)
            v_root, v_val = uf.find(v)
            if u_root == v_root:
                res.append(u_val / v_val)
            else:
                res.append(-1.0)
        
        return res

    # Followup: Contradictions and detecting? If alr in same component and provided values don't match currently tracked values for roots.
    # r1 == r2 and not math.isclose(n1_val / n2_val, val)
