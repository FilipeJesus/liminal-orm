from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError

from benchling_sdk.errors import BenchlingError
from liminal.connection import BenchlingConnection
from liminal.utils import (
    DEFAULT_RATE_LIMITED_PAUSE_SECONDS,
    RateLimiter,
    _rate_limiters,
    get_rate_limited_pause_seconds,
    get_rate_limiter,
)


def _connection(**kwargs) -> BenchlingConnection:
    return BenchlingConnection(
        tenant_name="pizzahouse-test",
        api_client_id="id",
        api_client_secret="secret",
        **kwargs,
    )


def _rate_limited_error(headers: dict[str, str]) -> BenchlingError:
    return BenchlingError(
        status_code=429, headers=headers, json=None, content=None, parsed=None
    )


class TestBenchlingConnectionRateLimit:
    def test_defaults_fit_benchling_limit_of_300_per_30_seconds(self) -> None:
        connection = _connection()
        assert connection.rate_limit_burst == 50
        assert connection.rate_limit_requests_per_second == 8.0
        # A token bucket sends at most burst + window * rate requests in any window.
        assert (
            connection.rate_limit_burst + 30 * connection.rate_limit_requests_per_second
            <= 300
        )

    def test_custom_values(self) -> None:
        connection = _connection(
            rate_limit_burst=50, rate_limit_requests_per_second=0.8
        )
        assert connection.rate_limit_burst == 50
        assert connection.rate_limit_requests_per_second == 0.8

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"rate_limit_burst": 0},
            {"rate_limit_requests_per_second": 0},
            {"rate_limit_requests_per_second": -1},
        ],
    )
    def test_rejects_non_positive_values(self, kwargs: dict) -> None:
        with pytest.raises(ValidationError):
            _connection(**kwargs)


class TestGetRateLimiter:
    def test_uses_connection_values_and_is_shared_per_tenant(self) -> None:
        service = MagicMock()
        service.benchling_tenant = "rate-limiter-test-tenant"
        service.connection = _connection(
            rate_limit_burst=7, rate_limit_requests_per_second=3.0
        )
        _rate_limiters.pop(service.benchling_tenant, None)
        try:
            limiter = get_rate_limiter(service)
            assert limiter.burst == 7
            assert limiter.requests_per_second == 3.0
            assert get_rate_limiter(service) is limiter
        finally:
            _rate_limiters.pop(service.benchling_tenant, None)


class TestRateLimiter:
    def test_burst_does_not_wait(self) -> None:
        limiter = RateLimiter(requests_per_second=10, burst=3)
        with patch("liminal.utils.time.sleep") as sleep:
            for _ in range(3):
                limiter.acquire()
        sleep.assert_not_called()

    def test_waits_for_refill_after_burst(self) -> None:
        limiter = RateLimiter(requests_per_second=10, burst=1)
        with (
            patch("liminal.utils.time.monotonic", return_value=limiter._updated_at),
            patch("liminal.utils.time.sleep") as sleep,
        ):
            limiter.acquire()
            limiter.acquire()
        sleep.assert_called_once()
        assert sleep.call_args.args[0] == pytest.approx(0.1)

    def test_on_rate_limited_pauses_next_request(self) -> None:
        limiter = RateLimiter(requests_per_second=10, burst=250)
        with (
            patch("liminal.utils.time.monotonic", return_value=limiter._updated_at),
            patch("liminal.utils.time.sleep") as sleep,
        ):
            limiter.on_rate_limited(pause_seconds=2.0)
            limiter.acquire()
        assert sleep.call_args.args[0] == pytest.approx(2.1)


class TestGetRateLimitedPauseSeconds:
    def test_uses_retry_after(self) -> None:
        error = _rate_limited_error({"Retry-After": "3"})
        assert get_rate_limited_pause_seconds(error) == 3.0

    def test_falls_back_to_rate_limit_reset(self) -> None:
        error = _rate_limited_error({"x-rate-limit-reset": "12"})
        assert get_rate_limited_pause_seconds(error) == 12.0

    @pytest.mark.parametrize(
        "headers", [{}, {"Retry-After": "soon"}, {"Retry-After": "0"}]
    )
    def test_defaults_without_usable_header(self, headers: dict[str, str]) -> None:
        error = _rate_limited_error(headers)
        assert (
            get_rate_limited_pause_seconds(error) == DEFAULT_RATE_LIMITED_PAUSE_SECONDS
        )
