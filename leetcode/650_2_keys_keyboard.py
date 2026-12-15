from math import isqrt
from collections import defaultdict

class Solution:
    def minSteps(self, n: int) -> int:
        '''
        Begin with 1, want to achieve n
        Can pick a number in sequence that we want to double at, can pick from latest number in sequence

        Work backwards from n
        dp[i] = number of operations to achieve i
        dp[i] = min over dp[j] where j = i/k and j is an integer > 1 + 1 (copy) + (k - 1) pastes
        '''
        if n == 1:
            return 0

        # First determine prime numbers, then check divisibility by prime numbers
        non_primes = set() # Sieve of Eratosthenes
        primes = set()
        for num in range(2, n + 1):
            if num not in non_primes:
                primes.add(num)
                multiplier = 2
                while num * multiplier <= n:
                    non_primes.add(num * multiplier)
                    multiplier += 1
        
        # Use the mapping of prime numbers
        if n in primes:
            return n
        
        # We know that the number is not prime so we must find its prime factorization
        # We have a list of primes in order
        # First 1 must be copied and pasted to achieve the smallest prime
        prime_factorization = defaultdict(int)
        for prime in primes:
            while n % prime == 0:
                prime_factorization[prime] += 1
                n //= prime

        # How do we use prime factorization? For example consider 24 = 2^3 * 3^1
        # To achieve 2^3, copy+paste 1 for 2, then copy+paste 2 for 4, then copy+paste 4 for 8
        # Then copy+paste+paste for 3^1
        res = 0
        for prime, freq in prime_factorization.items():
            res += prime * freq # to achieve the value in the first place given accumulator, we perform 1 copy + (prime - 1) pastes which is just equal to the prime
            # repeat this freq number of times
        
        return res
