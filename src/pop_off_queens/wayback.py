"""Wayback listener history.

Kworb's song pages are not in the Internet Archive for this window. The
monthly-listeners table is. Those captures become a reach series. They do
not become index history: a day with listeners and nothing else is not a
composite score, and the missing days are not filled in.
"""

from __future__ import annotations

import json
import logging
from datetime import date, datetime, timezone

from pop_off_queens.config import Config
from pop_off_queens.http_client import FetchError, HttpCache
from pop_off_queens.parse_kworb import listeners_for_peers

log = logging.getLogger(__name__)

LISTENERS_URL = "https://kworb.net/spotify/listeners.html"
CDX = "https://web.archive.org/cdx/search/cdx"


def wayback_listener_rows(
    config: Config,
    cache: HttpCache,
    run_id: str,
    start: date = date(2026, 11, 1),
    end: date | None = None,
) -> list[tuple]:
    end = end or datetime.now(timezone.utc).date()
    query = (
        f"{CDX}?url=kworb.net/spotify/listeners.html"
        f"&from={start.strftime('%Y%m%d')}&to={end.strftime('%Y%m%d')}"
        "&output=json&fl=timestamp,statuscode&filter=statuscode:200"
    )
    try:
        body = cache.get(query, immutable=True)
    except FetchError as exc:
        log.warning("wayback CDX skipped: %s", exc)
        return []
    timestamps = _one_per_day(body)
    if not timestamps:
        log.info("wayback has no listeners captures in the window")
        return []
    now = datetime.now(timezone.utc)
    rows: list[tuple] = []
    for timestamp in timestamps:
        snapshot = date(int(timestamp[0:4]), int(timestamp[4:6]), int(timestamp[6:8]))
        url = f"https://web.archive.org/web/{timestamp}id_/{LISTENERS_URL}"
        try:
            html = cache.get(url, immutable=True)
            peers = listeners_for_peers(html, config.artists)
        except (FetchError, Exception) as exc:  # noqa: BLE001 — skip a bad capture, keep the rest
            log.warning("wayback capture %s skipped: %s", timestamp, exc)
            continue
        captured_at = datetime.strptime(timestamp, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
        for artist_key, listener in peers.items():
            rows.append(
                (
                    snapshot,
                    artist_key,
                    listener.spotify_artist_id,
                    listener.monthly_listeners,
                    listener.listeners_daily_change,
                    listener.listener_rank,
                    listener.peak_rank,
                    listener.peak_listeners,
                    "wayback",
                    url,
                    captured_at,
                    now,
                    run_id,
                )
            )
    log.info("wayback listener rows: %s across %s captures", len(rows), len(timestamps))
    return rows


def _one_per_day(body: str) -> list[str]:
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return []
    latest: dict[str, str] = {}
    for row in payload[1:]:
        if len(row) < 2 or row[1] != "200":
            continue
        timestamp = row[0]
        day = timestamp[:8]
        if timestamp > latest.get(day, ""):
            latest[day] = timestamp
    return [latest[day] for day in sorted(latest)]
