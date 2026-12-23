"""Optional sources. Each one no-ops, with a log line, when it is not configured."""

from __future__ import annotations

import json
import logging
import os
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone

from pop_off_queens.config import Config
from pop_off_queens.http_client import USER_AGENT

log = logging.getLogger(__name__)


def _spotify_token(client_id: str, secret: str) -> str:
    import base64

    body = urllib.parse.urlencode({"grant_type": "client_credentials"}).encode()
    pair = base64.b64encode(f"{client_id}:{secret}".encode()).decode()
    request = urllib.request.Request(
        "https://accounts.spotify.com/api/token",
        data=body,
        headers={
            "User-Agent": USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded",
            "Authorization": f"Basic {pair}",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode())
    return payload["access_token"]


def fetch_youtube_channels(config: Config, snapshot_date: date, run_id: str) -> list[tuple]:
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key:
        log.info("youtube api is off: Kworb view velocity is the social-heat source")
        return []
    now = datetime.now(timezone.utc)
    rows = []
    for artist in config.artists:
        if not artist.youtube_handle:
            continue
        query = urllib.parse.urlencode(
            {
                "part": "statistics",
                "forHandle": artist.youtube_handle,
                "key": key,
            }
        )
        url = f"https://www.googleapis.com/youtube/v3/channels?{query}"
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.loads(response.read().decode())
        except Exception as exc:  # noqa: BLE001 — one artist should not sink the run
            log.warning("youtube api failed for %s: %s", artist.artist_key, exc)
            continue
        items = payload.get("items") or []
        if not items:
            log.info("youtube api returned no channel for %s", artist.youtube_handle)
            continue
        stats = items[0].get("statistics") or {}
        rows.append(
            (
                snapshot_date,
                artist.artist_key,
                items[0].get("id"),
                _optional_int(stats.get("subscriberCount")),
                _optional_int(stats.get("viewCount")),
                _optional_int(stats.get("videoCount")),
                now,
                run_id,
            )
        )
    log.info("youtube api channels: %s", len(rows))
    return rows


def _optional_int(value: object) -> int | None:
    if value is None or value == "":
        return None
    return int(value)
