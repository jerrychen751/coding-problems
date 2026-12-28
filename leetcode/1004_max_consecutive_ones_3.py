class Solution:
    def longestOnes(self, nums: list[int], k: int) -> int:
        zeros = 0 # in window
        n = len(nums)
        res = 0
        i = 0
        for j in range(n):
            zeros += int(nums[j] == 0)
            while zeros > k:
                zeros -= int(nums[i] == 0)
                i += 1
            
            res = max(res, j - i + 1)
        
        return res
