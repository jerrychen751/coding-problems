class Solution:
    def countCommas(self, n: int) -> int:
        '''
        Split into ranges; determine 2 things
        1. How many commas: c
        2. Times how many numbers: m
        '''
        s = str(n)
        length = len(s)
        n_blocks = (length - 1) // 3 + 1 # correctly count number of blocks given non-full and full block scenarios
        commas = 0

        if n < 1000:
            return 0

        # The first n_blocks - 1 blocks are entirely filled
        # Each block contributes block_idx commas
        for idx in range(n_blocks - 1):
            block_size = 999 * 10**(3 * idx)
            commas += block_size * idx # block_size * commas
        
        # The last block contributes n - (count in prev blocks)
        last_block_size = n - int("9" * 3 * (n_blocks - 1))
        commas += last_block_size * (n_blocks - 1)
        return commas
