from typing import List


class Solution:
    def countElements(self, nums: List[int], k: int) -> int:
        '''
        [1, 1, 2, 2, 3, 3]; k = 2
        '''
        if k == 0:
            return len(nums)

        nums = sorted(nums)
        n = len(nums)
        n_greater = 0
        for i in range(n - 2, -1, -1):
            if nums[i] < nums[i + 1]:
                n_greater = n - i - 1

                if n_greater >= k:
                    return i + 1

        return 0
