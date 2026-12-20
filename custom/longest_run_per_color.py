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
