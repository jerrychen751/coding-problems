from typing import List


class Solution:
    def longestSubsequence(self, nums: List[int]) -> int:
        '''
        Each bit position has a freq. If that freq is even, the subsequence XOR result has a 0 in that bit. Longest subsequence which ensures that at least 1 is bit is nonzero.

        Two cases: 1) entire nums XORed is nonzero => return n. 2) entire nums XORed is zero => remove just a single element which guarantees odd since one bit only loses 1 freq
        '''
        xor = nums[0]
        n = len(nums)
        any_nonzero = False
        for i in range(1, n):
            xor ^= nums[i] 
            any_nonzero = any_nonzero or nums[i] != 0

        if xor != 0:
            return n
        return n - 1 if any_nonzero else 0 # edge case of all zeros; then removing single element still doesn't help
