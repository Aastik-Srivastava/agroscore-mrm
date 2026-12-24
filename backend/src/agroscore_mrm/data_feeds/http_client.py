"""Shared async HTTP client with exponential backoff and jitter on 429/5xx."""

from __future__ import annotations

import asyncio
import random
from typing import Any

import httpx


class TelemetryFetchError(RuntimeError):
    """Raised when an upstream telemetry request fails after retries."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


async def fetch_json_with_retry(
    url: str,
    params: dict[str, Any] | None = None,
    *,
    client: httpx.AsyncClient | None = None,
    timeout: float = 20.0,
    max_retries: int = 3,
    base_delay: float = 0.5,
) -> dict[str, Any]:
    """Fetch JSON from url with exponential backoff + jitter on HTTP 429/5xx or transport errors."""
    owns_client = client is None
    active_client = client or httpx.AsyncClient(timeout=timeout)
    last_exc: Exception | None = None
    last_status: int | None = None

    try:
        for attempt in range(max_retries + 1):
            try:
                resp = await active_client.get(url, params=params, timeout=timeout)
                last_status = resp.status_code
                if resp.status_code == 429 or resp.status_code >= 500:
                    if attempt < max_retries:
                        delay = base_delay * (2**attempt) + random.uniform(0.0, 0.25)
                        await asyncio.sleep(delay)
                        continue
                    raise TelemetryFetchError(
                        f"HTTP {resp.status_code} from {url} after {max_retries + 1} attempts",
                        status_code=resp.status_code,
                    )
                resp.raise_for_status()
                data: dict[str, Any] = resp.json()
                return data
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc
                if attempt < max_retries:
                    delay = base_delay * (2**attempt) + random.uniform(0.0, 0.25)
                    await asyncio.sleep(delay)
                    continue
                raise TelemetryFetchError(
                    f"Transport error fetching {url}: {exc}",
                    status_code=last_status,
                ) from exc
            except httpx.HTTPStatusError as exc:
                raise TelemetryFetchError(
                    f"HTTP {exc.response.status_code} fetching {url}",
                    status_code=exc.response.status_code,
                ) from exc
        raise TelemetryFetchError(
            f"Failed fetching {url}: {last_exc}",
            status_code=last_status,
        )
    finally:
        if owns_client:
            await active_client.aclose()
