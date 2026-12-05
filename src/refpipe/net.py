"""HTTP with one rate-limit lane per host, shared by every refpipe process on the machine."""

from __future__ import annotations

import fcntl
import time
from email.utils import parsedate_to_datetime
from importlib.metadata import version
from pathlib import Path

import httpx

# Seconds between requests on a lane. arXiv's API terms: at most one request every 3 s, one connection,
# across all of a user's machines; the lock below enforces it per machine.
LANES = {"arxiv": 3.0, "alphaxiv": 1.0}
RETRY_STATUS = (429, 503)
MAX_ATTEMPTS = 4

_client: httpx.Client | None = None


def get(url: str, lane: str, *, home: Path, email: str | None = None, timeout: float = 120.0) -> httpx.Response:
    """GET `url` on `lane`, honouring the lane's spacing and Retry-After. Returns the last response."""
    lock = home / "locks" / f"{lane}.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(MAX_ATTEMPTS):
        with lock.open("a+") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)  # held through the request: one connection per lane
            fh.seek(0)
            if (wait := float(fh.read() or 0) - time.time()) > 0:  # the file holds the lane's next allowed time
                time.sleep(wait)
            delay = LANES[lane]
            try:
                resp = _http(email).get(url, timeout=timeout)
                if resp.status_code in RETRY_STATUS and attempt < MAX_ATTEMPTS - 1:
                    delay = max(delay, _retry_after(resp) or 30.0 * (attempt + 1))  # every process backs off
            finally:
                fh.seek(0)
                fh.truncate()
                fh.write(repr(time.time() + delay))
        if resp.status_code not in RETRY_STATUS or attempt == MAX_ATTEMPTS - 1:
            return resp
    raise AssertionError("unreachable")


def _http(email: str | None) -> httpx.Client:
    global _client
    if _client is None:
        agent = f"refpipe/{version('refpipe')}" + (f" (mailto:{email})" if email else "")
        _client = httpx.Client(follow_redirects=True, headers={"User-Agent": agent})
    return _client


def _retry_after(resp: httpx.Response) -> float | None:
    value = resp.headers.get("Retry-After")
    if not value:
        return None
    if value.isdigit():
        return float(value)
    when = parsedate_to_datetime(value)
    return max(0.0, when.timestamp() - time.time())
