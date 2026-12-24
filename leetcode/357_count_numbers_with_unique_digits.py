from math import factorial

class Solution:
    def countNumbersWithUniqueDigits(self, n: int) -> int:
        if n == 0:
            return 1
        
        res = 0 # total count across all digits
        curr = 9 # starts off at 9 since first actual computation is 2-digit number and the 1st digit of 2-digit number is from 1-9
        for positions in range(n):
            # This fixes the number of digits in our number in range [0, 10^n)
            if positions == 0:
                res += 10
                continue
            curr *= (10 - positions)
            res += curr
        
        return res
