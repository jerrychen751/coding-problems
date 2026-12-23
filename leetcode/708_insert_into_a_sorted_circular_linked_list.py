from typing import Optional


# Definition for a Node.
class Node:
    def __init__(self, val=None, next=None):
        self.val = val
        self.next = next


class Solution:
    def insert(self, head: 'Optional[Node]', insertVal: int) -> 'Node':
        '''
        To insert a node into a linked list, we need references to the node before/after the node's inserted position.
        Let i, j be adjacent and index into the CLL. Then if i.val <= insertVal <= j.val this is a valid insertion place.
        '''
        # Edge case 1: no CLL
        if head is None:
            new_head = Node(insertVal)
            new_head.next = new_head
            return new_head
        
        curr = head
        # Edge case 2: single node CLL
        if curr.next == curr:
            curr.next = Node(insertVal, curr)
            return head
        
        # > 2 nodes
        while curr is not None and curr.next is not None:
            if (
                # 1: We're at a point in CLL where we go from largest -> smallest value
                # Only insert here if insertion val > curr.val or insertion val < curr.next.val (largest/smallest & non-sorted neighbors)
                # 2: All elements equal (cannot tell beginning from end)
                (not curr.val <= curr.next.val or curr.next == head) and 
                (insertVal > curr.val or insertVal < curr.next.val)
            ) or (
                # Regular insertion
                curr.val <= insertVal <= curr.next.val
            ):
                nxt = curr.next
                curr.next = Node(insertVal, nxt)
                return head
            
            curr = curr.next
