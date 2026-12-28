from typing import List

class Solution:
    def getSubarrayBeauty(self, nums: List[int], k: int, x: int) -> List[int]:
        def num_to_idx(num: int) -> int:
            return num + 50
        def idx_to_num(idx: int) -> int:
            return idx - 50

        def find_xth_smallest(freqs: list[int]) -> int:
            total = 0 # number of elements <= idx - 50 in nums
            for i in range(50):
                total += freqs[i]
                if total >= x:
                    return idx_to_num(i)
            
            return 0

        # Determine the idx of x-th smallest integer
        n = len(nums)
        res = []
        freqs = [0] * 101 # freqs[i] is freq of value i - 50
        for i in range(k):
            idx = num_to_idx(nums[i])
            freqs[idx] += 1
        
        res.append(find_xth_smallest(freqs))

        for j in range(k, n): # nums[j] is added to window
            i = j - k # nums[i] is removed from window
            
            removed_idx = num_to_idx(nums[i])
            freqs[removed_idx] -= 1
            added_idx = num_to_idx(nums[j])
            freqs[added_idx] += 1

            res.append(find_xth_smallest(freqs))
        
        return res
