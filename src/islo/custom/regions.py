"""Resolve compute destinations through the authenticated control client."""

from __future__ import annotations

import asyncio
import threading
from contextlib import asynccontextmanager, contextmanager
from typing import Any
from urllib.parse import urlsplit

from ..core.http_client import AsyncHttpClient, HttpClient

COMPUTE_DISCOVERY_URL = "https://compute.invalid"


def default_compute_url(regions: Any) -> str:
    for region in regions.items:
        if region.is_default:
            url = region.api_url
            parsed = urlsplit(url)
            if parsed.scheme in ("http", "https") and parsed.netloc and parsed.hostname != "compute.invalid":
                return url.rstrip("/")
            break
    raise ValueError("GET /tenants/regions did not return a default region with a usable api_url")


class ComputeHttpClient(HttpClient):
    def configure_discovery(self, tenants: Any) -> None:
        self._tenants = tenants
        self._compute_url: str | None = None
        self._region_lock = threading.Lock()

    def _resolve(self, kwargs: Any) -> None:
        if kwargs.get("base_url") == COMPUTE_DISCOVERY_URL:
            kwargs["base_url"] = self.resolve_compute_url()

    def resolve_compute_url(self) -> str:
        with self._region_lock:
            if self._compute_url is None:
                self._compute_url = default_compute_url(self._tenants.list_tenant_compute_regions())
        return self._compute_url

    def request(self, *args: Any, **kwargs: Any) -> Any:
        self._resolve(kwargs)
        return super().request(*args, **kwargs)

    @contextmanager
    def stream(self, *args: Any, **kwargs: Any) -> Any:
        self._resolve(kwargs)
        with super().stream(*args, **kwargs) as response:
            yield response


class AsyncComputeHttpClient(AsyncHttpClient):
    def configure_discovery(self, tenants: Any) -> None:
        self._tenants = tenants
        self._compute_url: str | None = None
        self._region_lock = asyncio.Lock()

    async def _resolve(self, kwargs: Any) -> None:
        if kwargs.get("base_url") == COMPUTE_DISCOVERY_URL:
            kwargs["base_url"] = await self.resolve_compute_url()

    async def resolve_compute_url(self) -> str:
        async with self._region_lock:
            if self._compute_url is None:
                self._compute_url = default_compute_url(await self._tenants.list_tenant_compute_regions())
        return self._compute_url

    async def request(self, *args: Any, **kwargs: Any) -> Any:
        await self._resolve(kwargs)
        return await super().request(*args, **kwargs)

    @asynccontextmanager
    async def stream(self, *args: Any, **kwargs: Any) -> Any:
        await self._resolve(kwargs)
        async with super().stream(*args, **kwargs) as response:
            yield response
