"""Retry a provider request with backoff, for transient failures only (FR-54).

Shared by ORS and Open-Meteo -- both need the identical retry shape.
"""

import time
from collections.abc import Callable

import httpx

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_MAX_ATTEMPTS = 3


class ProviderError(Exception):
    """A provider kept failing after retrying transient errors."""


def request_with_retry(request: Callable[[], httpx.Response]) -> httpx.Response:
    """Retry a request up to 3 times, for transient failures only.

    Retries on request exceptions (timeouts, connection failures) and
    retryable HTTP status codes (429, 5xx), waiting 1s, then 2s, then 4s
    between attempts. Any other response -- including a non-retryable
    error status such as 404 -- is returned as-is; callers still need to
    check the status code themselves (see app.providers.ors.RouteNotFoundError).

    Args:
        request: Callable that sends one HTTP request when invoked and
            returns its response.

    Returns:
        The first response whose status code is not in the retryable set.

    Raises:
        ProviderError: Every attempt failed with a retryable error.
    """
    last_error: Exception | None = None
    for attempt in range(_MAX_ATTEMPTS):
        try:
            response = request()
        except httpx.RequestError as exc:
            # RequestError is the common parent of every transport-level
            # failure -- timeouts, DNS errors, refused connections, network
            # unreachable. Background: CODE_NOTES.md#provider-retry-scope.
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
    """Sleep with exponential backoff before the next attempt (1s, 2s, 4s)."""
    time.sleep(2**attempt)
