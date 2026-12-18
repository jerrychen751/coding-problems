class Solution:
    def partitionDisjoint(self, nums: list[int]) -> int:
        n = len(nums)
        left_max = nums[0]
        candidate_max = left_max # max of nums[:i + 1] (used as new left_max if left partition is expanded)
        partition_idx = 1 # nums[:partition_idx] is left partition, nums[partition_idx:] is right partition
        # size of left partition is also equal to partition_idx
        for i in range(1, n):
            candidate_max = max(candidate_max, nums[i])
            if not left_max <= nums[i]:
                partition_idx = i + 1
                left_max = max(left_max, candidate_max)

        return partition_idx
