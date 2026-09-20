"""Shared retry-with-backoff for outbound provider calls (FR-54).

Extracted here because Open-Meteo (chunk 5) needs the exact same retry
shape ORS (chunk 2) already had — a second real call site, not a guess
that this might be reusable someday.
"""

import time
from collections.abc import Callable

import httpx

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_MAX_ATTEMPTS = 3


class ProviderError(Exception):
    """A provider kept failing after retrying transient errors."""


def request_with_retry(request: Callable[[], httpx.Response]) -> httpx.Response:
    """Calls `request()` up to 3 times, backing off 1s/2s/4s, but only for
    transient failures (timeouts, 429, 5xx). Returns the first response
    that isn't a transient failure as-is — callers still need to check its
    status code themselves, since e.g. a 404 can be a real answer, not an
    error to retry past (see app.providers.ors.RouteNotFoundError).
    """
    last_error: Exception | None = None
    for attempt in range(_MAX_ATTEMPTS):
        try:
            response = request()
        except httpx.TimeoutException as exc:
            last_error = exc
            _sleep_before_retry(attempt)
            continue

        if response.status_code in _RETRYABLE_STATUS_CODES:
            last_error = ProviderError(f"provider returned {response.status_code}")
            _sleep_before_retry(attempt)
            continue

        return response

    raise ProviderError(f"failed after {_MAX_ATTEMPTS} attempts") from last_error


def _sleep_before_retry(attempt: int) -> None:
    time.sleep(2**attempt)  # 1s, then 2s, then 4s
