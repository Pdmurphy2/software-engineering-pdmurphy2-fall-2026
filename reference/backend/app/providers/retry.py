"""Retry a provider request with backoff, for transient failures only (FR-54).

Shared by ORS and Open-Meteo -- both need the identical retry shape.
"""

import time
from collections.abc import Callable

import httpx

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_MAX_ATTEMPTS = 3


class ProviderError(Exception):
    """A provider request failed after retries or returned an error status."""


def request_with_retry(request: Callable[[], httpx.Response]) -> httpx.Response:
    """Send a provider request up to three times (FR-54).

    Retry transport failures and HTTP 429, 500, 502, 503, and 504 responses.
    The current loop sleeps after each failed attempt: 1, 2, then 4 seconds,
    including after the final failure. Other responses are returned unchanged.

    Args:
        request: Callable that sends one request and returns its response.

    Returns:
        The first response outside the retryable status set. Callers must
        still check for non-retryable errors, such as 400 or 404.

    Raises:
        ProviderError: All three attempts fail with retryable errors.
    """
    last_error: Exception | None = None
    for attempt in range(_MAX_ATTEMPTS):
        try:
            response = request()
        except httpx.RequestError as exc:
            # Retry transport failures as well as HTTP errors.
            # Exception hierarchy: CODE_NOTES.md#provider-retry-scope.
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
    """Sleep 2**attempt seconds after a failed attempt, including the last one."""
    time.sleep(2**attempt)
