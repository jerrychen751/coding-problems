from typing import List

class Solution:
    def canPartitionGrid(self, grid: List[List[int]]) -> bool:
        m = len(grid)
        n = len(grid[0])
        total = sum(sum(row) for row in grid)
        
        # Evaluate horizontal cuts
        top = 0
        bottom = total
        for i in range(m):
            row_total = sum(grid[i])
            top += row_total
            bottom -= row_total

            if top == bottom:
                return True
        
        # Evaluate vertical cuts
        left = 0
        right = total
        for j in range(n):
            col_total = 0
            for i in range(m):
                col_total += grid[i][j]
            left += col_total
            right -= col_total

            if left == right:
                return True
        
        return False
