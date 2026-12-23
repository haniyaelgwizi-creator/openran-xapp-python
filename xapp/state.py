"""Thread-safe state shared by the simulator and read-only HTTP API."""
from copy import deepcopy
from threading import Lock
from uuid import uuid4


class StateStore:
    def __init__(self):
        self._lock = Lock()
        self._stream_id = uuid4().hex
        self._revision = 0
        self._state = None

    def publish(self, snapshot):
        with self._lock:
            self._revision += 1
            self._state = {**deepcopy(snapshot), "revision": self._revision,
                           "stream_id": self._stream_id}

    def read(self):
        with self._lock:
            return deepcopy(self._state)
