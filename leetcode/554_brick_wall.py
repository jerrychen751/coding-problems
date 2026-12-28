from collections import defaultdict
from typing import List

class Solution:
    def leastBricks(self, wall: List[List[int]]) -> int:
        '''
        Line cannot be either end of wall; if possible, interior edge is always better than arbitrarily through center of bricks
        crossed = height - edges
        '''
        height_wall = len(wall)
        width_wall = sum(wall[0])
        edge_counts = defaultdict(int) # edge_counts[i] stores number of edges at vertical index i
        for row in wall:
            width = 0
            for brick in row:
                width += brick
                edge_counts[width] += 1
        
        del edge_counts[width_wall]
        if len(edge_counts) == 0:
            return height_wall
            
        return height_wall - max(edge_counts.values())
