class Solution:
    def findSubsequences(self, nums: list[int]) -> list[list[int]]:
        n = len(nums)
        res = []
        def backtrack(idx: int, path: list[int]) -> None:
            if len(path) >= 2:
                res.append(path.copy())

            seen = set() # Same-length (subsequent for loop) = possibility of duplicate
            for i in range(idx, n):
                if not path or nums[i] >= path[-1]:
                    # fulfills condition; can use this next number
                    path.append(nums[i])
                    seq = tuple(path)
                    if seq not in seen:
                        seen.add(seq)
                        backtrack(i + 1, path)
                    path.pop()

        backtrack(0, [])
        return res
