from collections import defaultdict
from typing import List

class Solution:
    def maximumLength(self, nums: List[int], k: int) -> int:
        '''
        For each number, we perform two operations/attempts:
            - Don't use diff: for each diff, if we are able to create a subsequence ending in num (i.e., it's a key of the dict at dp[diff]), then we extend the max length by 1
            - Use diff: for each diff, determine the max subsequence length which does not end in num (must be different to use diff) and then set dp[diff + 1][num] = that length + 1
        
        O(nk) as long as we are able to determine max subsequence length not ending in num in O(1) time (cached for each diff level)
        '''
        dp = [{} for _ in range(k + 1)]
        n = len(nums)
        best = [[0, 0] for _ in range(k + 1)]

        def update_best(best: list[list[int]], diff: int, val: int) -> None:
            if diff < 0 or diff >= len(best):
                return

            if val > best[diff][0]:
                best[diff][1] = best[diff][0]
                best[diff][0] = val
            elif val > best[diff][1]:
                best[diff][1] = val

        for num in nums:
            # Don't use diff
            for diff in range(k + 1):
                if num not in dp[diff]:
                    # We only want to initialize it for base case of diff == 0 as we start a new subsequence with num
                    if diff == 0:
                        dp[diff][num] = 1
                        update_best(best, diff, 1)
                else:
                    dp[diff][num] += 1
                    update_best(best, diff, dp[diff][num])
            
            # Use diff
            # Base case is we can pick best out of dp[0] which doesn't end in num
            for diff in range(k):
                # Can use first in (a, b) best; the actual largest subsequence length doesn't end in num
                if num not in dp[diff] or dp[diff][num] != best[diff][0]:
                    new_len = best[diff][0] + 1
                # Otherwise use the 2nd largest value
                else:
                    new_len = best[diff][1] + 1

                if num not in dp[diff + 1] or dp[diff + 1][num] < new_len:
                    dp[diff + 1][num] = new_len
                    update_best(best, diff + 1, new_len)
                    
        return max(max(pair) for pair in best)
