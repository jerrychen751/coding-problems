class Solution:
    def largestPalindromic(self, num: str) -> str:
        n_digits = 10
        res = [] # build first half of palindrome, then depending on whether there's an odd freq or not we use
        # "".join(res + [middle] + res[::-1])
        digit_freqs = [0] * n_digits
        
        for char in num:
            digit_freqs[int(char)] += 1
        
        center_digit = -1
        for digit in range(n_digits - 1, 0, -1):
            freq = digit_freqs[digit]
            if freq % 2 == 0:
                res.extend([f"{digit}"] * (freq // 2))
            else:
                res.extend([f"{digit}"] * ((freq - 1) // 2))

                # Use this as the center digit; may have odd freq
                if center_digit == -1:
                    center_digit = digit
        
        # Deal with zeros separately
        if not res:
            # no even-freq nonzero digits
            if center_digit == -1:
                # no nonzero digit w/ odd freq
                return "0"
            return f"{center_digit}"
        
        # Zeros should always come last
        zeros_freq = digit_freqs[0]
        if zeros_freq % 2 == 0:
            res.extend(["0"] * (zeros_freq // 2))
        else:
            res.extend(["0"] * ((zeros_freq - 1) // 2))
            if center_digit == -1:
                center_digit = 0
        
        if center_digit == -1:
            return "".join(res + res[::-1])
        return "".join(res + [f"{center_digit}"] + res[::-1])
