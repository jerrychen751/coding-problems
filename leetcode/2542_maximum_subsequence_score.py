import heapq


class Solution1:
    def maxScore(self, nums1: list[int], nums2: list[int], k: int) -> int:
        # Sort by descending num2 so that when iterating through, only pairs[:i + 1] work
        # i.e. as long as we fix pairs[i][0] as the minimum in chosen nums2, every pairs[j][1] fulfills this as long as j=0..i
        pairs = sorted(zip(nums2, nums1), reverse=True)
        accumulator = 0
        min_heap = [] # store up to k elements; at k + 1, evict smallest element
        n = len(pairs)
        best_score = 0
        for i in range(n):
            num2, num1 = pairs[i] # num2 is our guaranteed min of all num2
            heapq.heappush(min_heap, num1)
            accumulator += num1
            if len(min_heap) > k:
                x = heapq.heappop(min_heap)
                accumulator -= x
            if len(min_heap) == k: # not allowed to try candidate best_score when len < k
                best_score = max(best_score, accumulator * num2)
        
        return best_score


class Solution2:
    def maxScore(self, nums1: list[int], nums2: list[int], k: int) -> int:
        '''
        We have two integer arrays of the same length. We wish to select k indices forming a subsequence which maximizes score. Our score is the sum of seq1 * min(seq2)

        2 heaps: h1 and h2 with numbers from nums1 and nums2 respectively.
        Let s be set of k chosen elements; start with largest in h1; accumulate sum
        Pop element w/ smallest corresponding nums2. Find largest element in nums2 not in 
        '''
        h1 = [(-num, idx) for idx, num in enumerate(nums1)] # max heap for values in nums1
        h2 = [] # min heap for values in indices

        heapq.heapify(h1)
        accumulator = 0

        # klog(n) time
        while h1 and len(h2) < k:
            num1, idx = heapq.heappop(h1)
            num1 = -num1
            accumulator += num1
            heapq.heappush(h2, (nums2[idx], idx))
        
        best_score = accumulator * h2[0][0]
        # Try remaining elements
        # Pop from h2, try next largest from h1
        while h1:
            num2, idx = heapq.heappop(h2)
            num1 = nums1[idx]
            accumulator -= num1

            # Overwrite discarded num1 with new element under consideration and its idx
            while h1:
                num1, idx = heapq.heappop(h1)
                num1 = -num1
                # idx corresponding to next best num1 candidate has smaller num2 than least of chosen indices; skip
                if nums2[idx] <= num2:
                    continue
                heapq.heappush(h2, (nums2[idx], idx)) # add idx + nums2[idx] where idx is of next largest element in num1
                # now we have chance of improving
                accumulator += num1
                best_score = max(best_score, accumulator * h2[0][0])
                break
        
        return best_score
