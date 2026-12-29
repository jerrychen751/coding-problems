import random

class RandomizedSet:
    def __init__(self) -> None:
        self.container = {} # maps val -> idx in dense array
        self.array = []

    def insert(self, val: int) -> bool:
        if val in self.container:
            return False
        self.array.append(val)
        self.container[val] = len(self.array) - 1
        return True

    def remove(self, val: int) -> bool:
        if val not in self.container:
            return False
        idx = self.container[val]
        
        # Swap element with last element of array, then pop
        self.array[idx], self.array[-1] = self.array[-1], self.array[idx]
        self.container[self.array[idx]] = idx # last element now in position idx in array
        self.array.pop()
        del self.container[val]
        return True

    def getRandom(self) -> int:
        if not self.container:
            raise ValueError("No objects in the randomized set")
        return random.choice(self.array)



# Your RandomizedSet object will be instantiated and called as such:
# obj = RandomizedSet()
# param_1 = obj.insert(val)
# param_2 = obj.remove(val)
# param_3 = obj.getRandom()
