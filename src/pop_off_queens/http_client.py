"""Polite HTTP fetch with a disk cache. Tests pass a fake transport."""

from __future__ import annotations

import hashlib
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

USER_AGENT = (
    "pop-off-queens/0.1 (personal portfolio research; "
    "+https://github.com/SurivivalOfTheFittest/pop_off_queens)"
)


class FetchError(RuntimeError):
    pass


def default_transport(url: str, timeout: float = 45) -> str:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            charset = response.headers.get_content_charset() or "utf-8"
    except urllib.error.HTTPError as exc:
        raise FetchError(f"{exc.code} for {url}") from exc
    except urllib.error.URLError as exc:
        raise FetchError(f"request failed for {url}: {exc.reason}") from exc
    return raw.decode(charset, errors="replace")


class HttpCache:
    """Cache live pages for the UTC day, and immutable Wayback captures forever."""

    def __init__(
        self,
        root: Path,
        delay_s: float = 1.25,
        transport=default_transport,
        today: date | None = None,
    ) -> None:
        self.root = root
        self.delay_s = delay_s
        self.transport = transport
        self.today = today or datetime.now(timezone.utc).date()
        self.root.mkdir(parents=True, exist_ok=True)
        self._last_fetch = 0.0

    def get(self, url: str, *, refresh: bool = False, immutable: bool = False) -> str:
        path = self.root / f"{self._key(url, immutable)}.html"
        if path.exists() and not refresh:
            return path.read_text(encoding="utf-8")
        self._pause()
        body = self.transport(url)
        path.write_text(body, encoding="utf-8")
        return body

    def _pause(self) -> None:
        if self.delay_s <= 0:
            return
        elapsed = time.monotonic() - self._last_fetch
        if self._last_fetch and elapsed < self.delay_s:
            time.sleep(self.delay_s - elapsed)
        self._last_fetch = time.monotonic()

    def _key(self, url: str, immutable: bool) -> str:
        digest = hashlib.sha256(url.encode()).hexdigest()[:24]
        if immutable:
            return f"frozen_{digest}"
        return f"{self.today.isoformat()}_{digest}"
