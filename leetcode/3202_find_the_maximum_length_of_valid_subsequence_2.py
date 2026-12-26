from typing import List

class Solution:
    def maximumLength(self, nums: List[int], k: int) -> int:
        n = len(nums)
        dp = [[1 for _ in range(k)] for _ in range(n)] # dp[i][j] = max len of subseq ending at nums[i] where adj elements mod k are j

        for i in range(1, n):
            used = [False for _ in range(k)]
            for prev in range(i - 1, -1, -1):
                rem = (nums[prev] + nums[i]) % k
                if used[rem]:
                    continue
                used[rem] = True
                dp[i][rem] = dp[prev][rem] + 1
        
        return max(max(row) for row in dp)
