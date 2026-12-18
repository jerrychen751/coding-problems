class Solution:
    def countServers(self, grid: list[list[int]]) -> int:
        '''
        1. Track presence of server in row/col
        2. If we see a server and there's already a server on that row/col, increment
        '''
        m = len(grid)
        n = len(grid[0])
        rows = [0] * m
        cols = [0] * n
        res = 0
        new = set() # hold tuples of coords of computers where there were previously no other servers in row/col
        for i in range(m):
            for j in range(n):
                if grid[i][j] == 0:
                    continue

                if rows[i] == 0 and cols[j] == 0:
                    new.add((i, j))
                else:
                    res += 1
                rows[i] += 1
                cols[j] += 1

        for i, j in new:
            if rows[i] > 1 or cols[j] > 1:
                res += 1

        return res
