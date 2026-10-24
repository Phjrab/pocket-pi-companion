"""Bounded, volatile conversation turns. No disk, network, or sensor access."""
from collections import deque


class ConversationMemory:
    """Main-thread-owned history; a turn is an atomic user/assistant pair."""
    def __init__(self, max_turns=4, max_bytes=8192):
        if not 1 <= max_turns <= 4 or not 1 <= max_bytes <= 8192:
            raise ValueError('Invalid conversation memory bounds')
        self.max_turns, self.max_bytes = max_turns, max_bytes
        self._turns = deque()
        self._bytes = 0

    def remember(self, user, assistant):
        if not all(isinstance(text, str) and text.strip() for text in (user, assistant)):
            return False
        size = len(user.encode('utf-8')) + len(assistant.encode('utf-8'))
        if size > self.max_bytes:
            return False  # Never truncate Korean or leave half of a turn.
        self._turns.append((user, assistant, size)); self._bytes += size
        while len(self._turns) > self.max_turns or self._bytes > self.max_bytes:
            self._bytes -= self._turns.popleft()[2]
        return True

    def snapshot(self):
        return tuple((role, text) for user, assistant, _ in self._turns
                     for role, text in (('user', user), ('assistant', assistant)))

    def clear(self):
        self._turns.clear(); self._bytes = 0
