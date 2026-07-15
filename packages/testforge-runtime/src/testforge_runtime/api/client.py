"""API client base — the layer firefly stubbed and APTF's examples assumed.

Wraps httpx with auth, logging, and typed errors. Resource clients subclass
this (mirroring firefly's api/clients/ intent, now actually implemented).
"""

from __future__ import annotations

from typing import Any

import httpx

from testforge_core.errors import ApiError
from testforge_core.logging import log


class ApiClient:
    """Thin httpx wrapper with bearer auth and raise-for-status semantics."""

    def __init__(
        self,
        base_url: str,
        *,
        token: str | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 30.0,
    ) -> None:
        merged = {"Accept": "application/json", **(headers or {})}
        if token:
            merged["Authorization"] = f"Bearer {token}"
        self._client = httpx.Client(base_url=base_url, headers=merged, timeout=timeout)

    # ── Verbs ────────────────────────────────────────────────────────────
    def get(self, path: str, **kwargs: Any) -> httpx.Response:
        return self._request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> httpx.Response:
        return self._request("POST", path, **kwargs)

    def put(self, path: str, **kwargs: Any) -> httpx.Response:
        return self._request("PUT", path, **kwargs)

    def patch(self, path: str, **kwargs: Any) -> httpx.Response:
        return self._request("PATCH", path, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> httpx.Response:
        return self._request("DELETE", path, **kwargs)

    def _request(self, method: str, path: str, *, expect_status: int | None = None, **kwargs: Any) -> httpx.Response:
        response = self._client.request(method, path, **kwargs)
        log.info(f"{method} {path} -> {response.status_code}")
        if expect_status is not None and response.status_code != expect_status:
            raise ApiError(response.status_code, path, f"expected {expect_status}")
        return response

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "ApiClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()
