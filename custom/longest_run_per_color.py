'''
Longest Run Per Color

A sidewalk is a row of blocks, and each block is painted one of nine colors. You are
given an integer array sidewalk, where sidewalk[i] is the color of the ith block,
numbered from 1 to 9.

An inspector walks the sidewalk and asks about several colors. You are also given an
integer array query, where each query[j] is a color. For each queried color, find the
length of the longest group of adjacent blocks that are all painted that color.

Return an array answer of the same length as query, where answer[j] is the longest run
of color query[j] in sidewalk. If a queried color does not appear on the sidewalk, its
answer is 0.

Example 1:

    Input: sidewalk = [1,1,1,3,3,9,1], query = [1,3,9,4]
    Output: [3,2,1,0]
    Explanation: Color 1 appears in a run of three blocks and later in a run of one, so
    its longest run is 3. Color 3 has one run of two blocks, and color 9 has one run of
    a single block. Color 4 never appears, so its answer is 0.

Example 2:

    Input: sidewalk = [1,2,3,4], query = [2,2,5]
    Output: [1,1,0]
    Explanation: Every block has a different color, so each color on the sidewalk has a
    longest run of 1. A color can be queried more than once.

Constraints:

- 0 <= sidewalk.length <= 10^5
- 1 <= query.length <= 10^5
- 1 <= sidewalk[i], query[j] <= 9
'''

from collections import defaultdict


def max_counts(sidewalk: list[int], query: list[int]) -> list[int]:
    if len(sidewalk) == 0:
        return [0] * len(query)

    color = sidewalk[0]
    length = 1
    max_length = defaultdict(int) # color -> max length seen so far in iteration
    n = len(sidewalk)

    for i in range(1, n):
        c = sidewalk[i] # curr element/index color
        if c == color:
            length += 1
        else:
            max_length[color] = max(max_length[color], length)
            color = c
            length = 1

    max_length[color] = max(max_length[color], length)

    res = []
    for q in query:
        res.append(max_length[q])
    return res
