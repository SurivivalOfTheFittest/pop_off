"""Sound-page readings for singles released in the past four months.

`config/tiktok_sounds.yml` lists each recent single and its sound page.
The page HTML does not include the video count. The run asks TikTok for
that sound id, and the answer is the number the page prints. One page is
one count. A second upload of the same title is a different id and is ignored.
A song stays only when its release date falls inside the four months before
the snapshot. An artist with no such single gets no row. Two songs in the
window are two rows. The mart adds those counts, and stays null when any
song in the window has no count.
"""

from __future__ import annotations

import calendar
import logging
import re
import time
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import yaml

from pop_off_queens.config import Config

log = logging.getLogger(__name__)

SEARCH = "https://www.tiktok.com/api/search/music/full/"
WARM_URL = "https://www.tiktok.com/music/Savage-6800996740322297858?lang=en"
EMBED = "https://www.tiktok.com/embed/@{handle}"

_PRECISIONS = {"day", "chart_week", "month", "unknown"}
_SOUND_ID = re.compile(r"/music/.+-(\d+)(?:\?|$)")


@dataclass(frozen=True)
class SoundReading:
    artist_key: str
    title: str
    released_on: date | None
    date_precision: str
    sound_url: str | None
    video_count: int | None
    counted_on: date | None


def window_start(snapshot: date) -> date:
    """The first day that still counts: the snapshot date minus four calendar months."""
    month = snapshot.month - 4
    year = snapshot.year
    if month <= 0:
        month += 12
        year -= 1
    day = min(snapshot.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def qualifies(released_on: date | None, precision: str, snapshot: date) -> bool:
    """A day or chart week counts on its date. A month counts when that month reaches the window."""
    if released_on is None or precision == "unknown":
        return False
    start = window_start(snapshot)
    if precision in {"day", "chart_week"}:
        return released_on >= start
    if precision == "month" and released_on.day == 1:
        last = date(released_on.year, released_on.month, calendar.monthrange(released_on.year, released_on.month)[1])
        return last >= start
    return False


def load_sound_rows(config: Config, snapshot: date, ingested_at: datetime, run_id: str) -> list[tuple]:
    readings = read_sounds(config.root / "config" / "tiktok_sounds.yml", config)
    names = {artist.artist_key: artist.name for artist in config.artists}
    rows = []
    for reading in readings:
        if not qualifies(reading.released_on, reading.date_precision, snapshot):
            continue
        rows.append(
            (
                snapshot,
                reading.artist_key,
                reading.title,
                True,
                True,
                _sound_id(reading.sound_url),
                reading.title,
                names[reading.artist_key],
                reading.video_count,
                1 if reading.sound_url else 0,
                reading.sound_url,
                ingested_at,
                run_id,
            )
        )
    return rows


def read_sounds(path: Path, config: Config) -> list[SoundReading]:
    if not path.exists():
        return []
    raw = yaml.safe_load(path.read_text()) or {}
    keys = {artist.artist_key for artist in config.artists}
    seen: set[tuple[str, str]] = set()
    readings: list[SoundReading] = []
    for row in raw.get("sounds") or []:
        artist_key = str(row.get("artist_key") or "")
        if artist_key not in keys:
            raise ValueError(f"tiktok sound artist_key is not in the peer set: {artist_key}")
        title = str(row.get("title") or "").strip()
        if not title:
            raise ValueError(f"{artist_key} has an empty TikTok sound title")
        identity = (artist_key, title.casefold())
        if identity in seen:
            raise ValueError(f"duplicate TikTok sound for {artist_key}: {title}")
        seen.add(identity)
        precision = str(row.get("date_precision") or "unknown")
        if precision not in _PRECISIONS:
            raise ValueError(f"{artist_key} / {title} has a bad date_precision: {precision}")
        released_on = _parse_date(row.get("released_on"), f"{artist_key} / {title} released_on")
        video_count = _parse_count(row.get("video_count"), f"{artist_key} / {title}")
        counted_on = _parse_date(row.get("counted_on"), f"{artist_key} / {title} counted_on")
        if (video_count is None) != (counted_on is None):
            raise ValueError(f"{artist_key} / {title} needs both video_count and counted_on, or neither")
        sound_url = str(row.get("sound_url") or "").strip() or None
        if sound_url and "tiktok.com/music/" not in sound_url:
            raise ValueError(f"{artist_key} / {title} sound_url is not a TikTok sound page")
        if video_count is not None and sound_url is None:
            raise ValueError(f"{artist_key} / {title} has a count without a sound page")
        readings.append(
            SoundReading(
                artist_key=artist_key,
                title=title,
                released_on=released_on,
                date_precision=precision,
                sound_url=sound_url,
                video_count=video_count,
                counted_on=counted_on,
            )
        )
    return readings


def _parse_date(value, label: str) -> date | None:
    if value is None or value == "":
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise ValueError(f"{label} is not a date") from exc


def _parse_count(value, label: str) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"{label} video_count must be a whole number")
    return value


def _sound_id(url: str | None) -> str | None:
    if not url:
        return None
    match = _SOUND_ID.search(url)
    return match.group(1) if match else None


def video_count_for_sound(payload: dict, sound_id: str) -> int | None:
    """The count for this sound id. Other uploads of the same title stay out."""
    found: int | None = None

    def walk(obj) -> None:
        nonlocal found
        if found is not None:
            return
        if isinstance(obj, dict):
            info = obj.get("music_info") if isinstance(obj.get("music_info"), dict) else obj
            mid = str(info.get("id_str") or info.get("id") or "")
            count = info.get("user_count")
            if mid == sound_id and isinstance(count, int) and not isinstance(count, bool) and "title" in info:
                found = count
                return
            for value in obj.values():
                walk(value)
        elif isinstance(obj, list):
            for value in obj:
                walk(value)

    walk(payload)
    return found


def fill_sound_counts(rows: list[tuple], *, pause_s: float = 1.5) -> list[tuple]:
    """Fill a blank video_count from the request for that sound id."""
    pending = [row for row in rows if row[5] and row[8] is None]
    if not pending:
        return rows
    try:
        from curl_cffi import requests as cffi_requests
    except ImportError:
        log.info("tiktok counts are off: install curl_cffi")
        return rows
    session = cffi_requests.Session(impersonate="chrome131")
    try:
        session.get(WARM_URL, timeout=30)
    except Exception as exc:
        log.warning("tiktok warm failed: %s", exc)
        return rows
    counts: dict[str, int | None] = {}
    for index, row in enumerate(pending):
        sound_id, title, artist = row[5], row[2], row[7]
        if index:
            time.sleep(pause_s)
        try:
            counts[sound_id] = _request_count(session, sound_id, title, artist)
            if counts[sound_id] is None:
                time.sleep(pause_s)
                counts[sound_id] = _request_count(session, sound_id, title, artist)
        except Exception as exc:
            log.warning("tiktok count failed for %s: %s", title, exc)
            counts[sound_id] = None
        else:
            log.info("tiktok %s %s videos", title, counts[sound_id])
    filled = []
    for row in rows:
        if row[5] not in counts:
            filled.append(row)
            continue
        filled.append(row[:8] + (counts[row[5]],) + row[9:])
    return filled


def read_profile_handles(path: Path, config: Config) -> list[tuple[str, str]]:
    if not path.exists():
        return []
    raw = yaml.safe_load(path.read_text()) or {}
    keys = {artist.artist_key for artist in config.artists}
    seen: set[str] = set()
    handles: list[tuple[str, str]] = []
    for row in raw.get("profiles") or []:
        artist_key = str(row.get("artist_key") or "")
        if artist_key not in keys:
            raise ValueError(f"tiktok profile artist_key is not in the peer set: {artist_key}")
        if artist_key in seen:
            raise ValueError(f"duplicate TikTok profile for {artist_key}")
        seen.add(artist_key)
        handle = str(row.get("handle") or "").strip().lstrip("@")
        if not handle:
            raise ValueError(f"{artist_key} has an empty TikTok handle")
        handles.append((artist_key, handle))
    return handles


def likes_from_embed(html: str, handle: str) -> int | None:
    """The heart total on this verified profile card. Another account's count stays out."""
    needle = f'"uniqueId":"{handle}"'
    start = 0
    while True:
        start = html.find(needle, start)
        if start < 0:
            return None
        window = html[start:start + 450]
        next_card = window.find('"uniqueId":', len(needle))
        card = window if next_card < 0 else window[:next_card]
        match = re.search(r'"heartCount":(\d+)', card)
        if '"verified":true' in card and match:
            return int(match.group(1))
        start += len(needle)


def fetch_profile_likes(config: Config, *, pause_s: float = 1.2) -> list[tuple[str, str, int]]:
    """Likes from the profile card. A page that is not that handle is skipped."""
    wanted = read_profile_handles(config.root / "config" / "tiktok_profiles.yml", config)
    if not wanted:
        return []
    try:
        from curl_cffi import requests as cffi_requests
    except ImportError:
        log.info("tiktok likes are off: install curl_cffi")
        return []
    session = cffi_requests.Session(impersonate="chrome131")
    try:
        session.get(WARM_URL, timeout=30)
    except Exception as exc:
        log.warning("tiktok warm failed: %s", exc)
        return []
    found: list[tuple[str, str, int]] = []
    for index, (artist_key, handle) in enumerate(wanted):
        if index:
            time.sleep(pause_s)
        try:
            response = session.get(EMBED.format(handle=handle), timeout=30)
            likes = likes_from_embed(response.text or "", handle)
        except Exception as exc:
            log.warning("tiktok likes failed for %s: %s", handle, exc)
            continue
        if likes is None:
            log.warning("tiktok profile card did not match @%s", handle)
            continue
        log.info("tiktok @%s %s likes", handle, likes)
        found.append((artist_key, handle, likes))
    return found


def _request_count(session, sound_id: str, title: str, artist: str) -> int | None:
    """Look up this sound id. Search ranking moves, so keep paging while TikTok says there is more."""
    offset = 0
    for _ in range(4):
        response = session.get(
            SEARCH,
            params={"keyword": f"{title} {artist}", "offset": str(offset), "count": "20", "aid": "1988"},
            timeout=30,
        )
        if response.status_code != 200 or not response.text:
            raise RuntimeError(f"tiktok returned {response.status_code}")
        payload = response.json()
        status = payload.get("status_code")
        if status not in (0, None):
            raise RuntimeError(str(payload.get("status_msg") or f"tiktok status {status}"))
        count = video_count_for_sound(payload, sound_id)
        if count is not None:
            return count
        if not payload.get("has_more"):
            return None
        cursor = payload.get("cursor")
        offset = int(cursor) if str(cursor).isdigit() else offset + 20
    return None
