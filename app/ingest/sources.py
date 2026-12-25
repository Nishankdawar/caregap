"""Where records come from: the exported files, or the paged HTTP API."""
import json
import time
from pathlib import Path

import httpx

from app import config


class FileSource:
    def __init__(self, directory: str):
        self.dir = Path(directory)

    def members_page(self, page: int) -> dict:
        return json.loads((self.dir / f"members_page_{page}.json").read_text())

    def claims(self) -> dict:
        return json.loads((self.dir / "recent_claims.json").read_text())


class HttpSource:
    """Respects 3 requests/second and Retry-After; retries server and network errors."""

    def __init__(self, base_url: str, token: str, client: httpx.Client | None = None,
                 sleep=time.sleep, min_interval: float = 0.34, max_attempts: int = 5):
        self.client = client or httpx.Client(
            base_url=base_url, headers={"Authorization": f"Bearer {token}"}, timeout=15)
        self.sleep, self.min_interval, self.max_attempts = sleep, min_interval, max_attempts
        self._last = 0.0

    def _get(self, path: str, params: dict | None = None) -> dict:
        for attempt in range(1, self.max_attempts + 1):
            wait = self._last + self.min_interval - time.monotonic()
            if wait > 0:
                self.sleep(wait)
            self._last = time.monotonic()
            try:
                response = self.client.get(path, params=params)
            except httpx.TransportError:
                if attempt == self.max_attempts:
                    raise
                self.sleep(2 ** attempt)
                continue
            if attempt < self.max_attempts and response.status_code == 429:
                self.sleep(float(response.headers.get("Retry-After", 1)))
            elif attempt < self.max_attempts and response.status_code >= 500:
                self.sleep(2 ** attempt)
            else:
                response.raise_for_status()
                return response.json()
        raise AssertionError("unreachable")

    def members_page(self, page: int) -> dict:
        return self._get("members", {"page": page})

    def claims(self) -> dict:
        return self._get("claims/recent")


def configured_source():
    if config.VENDOR_API_URL:
        return HttpSource(config.VENDOR_API_URL.rstrip("/") + "/", config.VENDOR_API_TOKEN)
    return FileSource(config.DATA_DIR)
