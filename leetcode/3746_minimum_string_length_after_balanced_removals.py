class Solution:
    def minLengthAfterRemovals(self, s: str) -> int:
        # Continuously remove pairwise; if initial count is a_freq + b_freq we subtract 2 * min(a_freq, b_freq)
        a_freq = 0
        b_freq = 0
        for char in s:
            if char == 'a':
                a_freq += 1
            else:
                b_freq += 1
        
        return abs(a_freq - b_freq)
