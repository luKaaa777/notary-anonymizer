"""What the running app knows about itself: work in progress and the open window."""

import threading
import time

_lock = threading.Lock()
active_requests = 0      # files being read or anonymized right now
page_busy = False        # the page has files waiting or is working
last_ping = 0.0          # when the page last said it is open (monotonic)
closing_at = 0.0         # when the page said it is closing (monotonic)
update_state: str | None = None   # "installing" just before an update restarts the app


def begin() -> None:
    global active_requests
    with _lock:
        active_requests += 1


def end() -> None:
    global active_requests
    with _lock:
        active_requests -= 1


def ping(busy: bool) -> None:
    global last_ping, page_busy, closing_at
    last_ping, page_busy, closing_at = time.monotonic(), busy, 0.0


def closing() -> None:
    global closing_at, page_busy
    closing_at, page_busy = time.monotonic(), False


def idle() -> bool:
    """Nothing would be lost if the app restarted now."""
    return active_requests == 0 and not page_busy
