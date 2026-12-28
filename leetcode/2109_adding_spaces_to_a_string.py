class Solution:
    def addSpaces(self, s: str, spaces: list[int]) -> str:
        res = []
        prev = 0
        for space in spaces:
            res.append(s[prev:space])
            prev = space
        res.append(s[prev:])
        return " ".join(res)
