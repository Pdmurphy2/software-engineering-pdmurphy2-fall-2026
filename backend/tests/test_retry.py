import httpx
import pytest

from app.providers.retry import ProviderError, request_with_retry


def test_connect_error_is_retried_then_succeeds(monkeypatch):
    # found via external audit: the retry loop only caught
    # httpx.TimeoutException, a *sibling* of httpx.ConnectError under
    # httpx.RequestError, not a parent -- so a real connection failure
    # (DNS, refused, network unreachable) skipped retry entirely and
    # propagated as an unhandled exception instead of the documented
    # ProviderError/502.
    monkeypatch.setattr("app.providers.retry.time.sleep", lambda seconds: None)
    attempts = iter([httpx.ConnectError("connection refused"), httpx.ConnectError("connection refused")])

    def flaky_request():
        try:
            raise next(attempts)
        except StopIteration:
            return httpx.Response(200)

    response = request_with_retry(flaky_request)

    assert response.status_code == 200


def test_connect_error_gives_up_after_max_retries(monkeypatch):
    monkeypatch.setattr("app.providers.retry.time.sleep", lambda seconds: None)

    def always_fails():
        raise httpx.ConnectError("connection refused")

    with pytest.raises(ProviderError):
        request_with_retry(always_fails)


def test_timeout_exception_still_retries_then_succeeds(monkeypatch):
    # regression guard for the path that already worked -- broadening the
    # except clause to httpx.RequestError must not lose this
    monkeypatch.setattr("app.providers.retry.time.sleep", lambda seconds: None)
    attempts = iter([httpx.ConnectTimeout("timed out")])

    def flaky_request():
        try:
            raise next(attempts)
        except StopIteration:
            return httpx.Response(200)

    response = request_with_retry(flaky_request)

    assert response.status_code == 200


def test_a_retryable_status_code_still_retries_then_succeeds(monkeypatch):
    # regression guard for the OTHER existing path (503/429/etc, no
    # exception at all, just a bad status code)
    monkeypatch.setattr("app.providers.retry.time.sleep", lambda seconds: None)
    responses = iter([httpx.Response(503), httpx.Response(200)])

    response = request_with_retry(lambda: next(responses))

    assert response.status_code == 200
