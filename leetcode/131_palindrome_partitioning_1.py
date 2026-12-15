class Solution:
    def partition(self, s: str) -> list[list[str]]:
        res = []
        n = len(s)

        def backtrack(idx: int, path: list[str]) -> None:
            if idx >= n:
                res.append(path.copy())
                return
            
            # s[:idx] is valid palindrome partition, in path
            # find candidates to use as next element in path
            for i in range(idx, n):
                l = idx
                r = i
                is_palindrome = True
                while l < r:
                    if s[l] != s[r]:
                        is_palindrome = False
                        break
                    l += 1
                    r -= 1
                if is_palindrome:
                    path.append(s[idx:i + 1])
                    backtrack(i + 1, path)
                    path.pop()
        
        backtrack(0, [])

        return res
