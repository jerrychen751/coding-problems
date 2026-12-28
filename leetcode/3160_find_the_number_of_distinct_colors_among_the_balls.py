from typing import List

class Solution:
    def queryResults(self, limit: int, queries: List[List[int]]) -> List[int]:
        last_color = {} # ball -> color
        color_freqs = {} # color -> freqs
        colors = 0
        res = []

        for i, c in queries:
            # Decrement prev color
            prev_color = last_color.get(i, -1)
            if prev_color != -1:
                color_freqs[prev_color] -= 1
                if color_freqs[prev_color] == 0:
                    del color_freqs[prev_color]
            
            # Increment curr color
            last_color[i] = c
            if c not in color_freqs:
                color_freqs[c] = 1
            else:
                color_freqs[c] += 1
            
            # Update res
            res.append(len(color_freqs))
        
        return res
