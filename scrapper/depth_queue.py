class DepthQueue:
    def __init__(self, max_depth):
        self.queue = []
        self.max_depth = max_depth

    def enqueue(self, url, depth):
        if depth <= self.max_depth:
            self.queue.append((url, depth))

    def dequeue(self):
        return self.queue.pop(0) if self.queue else None

    def is_empty(self):
        return not self.queue