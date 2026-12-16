"""Server activity, for the launcher's idle exit (`dashboard --idle-exit N`, Phase 8.4).

Every /api request counts as activity: the app's open pages send POST /api/ping every 30 s, and the
OBS views poll the API. The server may exit once nothing has asked for N seconds, no request is in
flight (a long AI review) and the job queue is empty (`busy`).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable


class Activity:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._last = clock()
        self._inflight = 0

    def touch(self) -> None:
        with self._lock:
            self._last = self._clock()

    def begin(self) -> None:
        with self._lock:
            self._inflight += 1
            self._last = self._clock()

    def end(self) -> None:
        with self._lock:
            self._inflight -= 1
            self._last = self._clock()

    def idle_for(self) -> float:
        """Seconds since the last request ended; 0 while one is in flight."""
        with self._lock:
            return 0.0 if self._inflight else self._clock() - self._last


def watch_idle(activity: Activity, idle_s: float, busy: Callable[[], bool], exit_: Callable[[], None],
               stop: threading.Event, poll_s: float = 5.0) -> None:
    """Thread body: call exit_() once the server has been idle for idle_s and no job is active.

    A job that just finished counts as activity, so the window starts again after the last job.
    """
    while not stop.wait(poll_s):
        if busy():
            activity.touch()
        elif activity.idle_for() >= idle_s:
            exit_()
            return
