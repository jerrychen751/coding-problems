class Solution:
    def maxKilledEnemies(self, grid: list[list[str]]) -> int:
        '''
        At a boundary evaluate as far across row/col as possible (start, wall)
        '''
        m = len(grid)
        n = len(grid[0])
        col_bounds = [-1] * n # cols[j] = row index of the last boundary found; if i <= cols[j] there's no need to evaluate down col again
        col_enemies = [0] * n
        res = 0
        for i in range(m):
            row_enemies = 0
            row_bound = -1
            for j in range(n):
                if grid[i][j] == 'E':
                    continue
                if grid[i][j] == 'W':
                    row_bound = j
                    col_bounds[j] = i
                    row_enemies = 0
                    col_enemies[j] = 0
                    continue

                # at a boundary, we wish to evaluate across row and down col
                if j > row_bound:
                    c = row_bound + 1
                    while True:
                        if c >= n or grid[i][c] == 'W':
                            row_bound = c
                            break
                        if grid[i][c] == 'E':
                            row_enemies += 1
                        c += 1
                
                if i > col_bounds[j]:
                    r = col_bounds[j] + 1
                    while True:
                        if r >= m or grid[r][j] == 'W':
                            col_bounds[j] = r
                            break
                        if grid[r][j] == 'E':
                            col_enemies[j] += 1
                        r += 1

                res = max(res, row_enemies + col_enemies[j])
        
        return res
