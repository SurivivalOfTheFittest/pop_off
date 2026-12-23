"""Parse the Kworb pages this project actually uses.

The HTML is regular. A count check against the page's own track total
refuses a partial catalogue rather than scoring one. The exception is
Kworb's own cap: the songs table stops at 500 rows, sorted by lifetime
streams, even when the header total is higher. The header daily total
still covers the whole catalogue. The listed rows are the mix.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from html import unescape

from pop_off_queens.config import Artist


class ParseError(ValueError):
    pass


def title_is_frontline(title: str, phrases: tuple[str, ...]) -> bool:
    folded = unescape(title).casefold()
    return any(phrase in folded for phrase in phrases)


def _flatten(html: str) -> str:
    return re.sub(r"\s+", " ", html)


def parse_int(value: str) -> int:
    cleaned = value.strip().replace(",", "").replace("+", "")
    if cleaned in {"", "-", "–", "—"}:
        raise ParseError(f"not an integer: {value!r}")
    return int(cleaned)


def parse_count(value: str) -> int:
    """Blank daily cells on Kworb mean the track is listed and not moving."""
    if value.strip() in {"", "-", "–", "—"}:
        return 0
    return parse_int(value)


def _updated(html: str) -> date:
    match = re.search(r"Last updated:\s*(\d{4})/(\d{2})/(\d{2})", html)
    if not match:
        raise ParseError("page has no Last updated date")
    year, month, day = (int(part) for part in match.groups())
    return date(year, month, day)


_SUMMARY = re.compile(
    r'<td class="text">(Streams|Daily|Tracks)</td>\s*'
    r"<td[^>]*>([\d,]+)</td>\s*"
    r"<td[^>]*>([\d,]+)</td>\s*"
    r"<td[^>]*>([\d,]+)</td>\s*"
    r"<td[^>]*>([\d,]+)</td>"
)

# Kworb renders at most this many song rows. A longer catalogue is not a bad fetch.
KWORB_SONG_ROW_CAP = 500

_TRACK = re.compile(
    r'<td class="text"><div>(\*\s+)?'
    r'(?:<a href="https://open\.spotify\.com/track/([A-Za-z0-9]+)"[^>]*>)?'
    r"(.*?)"
    r"(?:</a>)?</div></td>\s*"
    r"<td>([\d,]*)</td>\s*"
    r"<td>([\d,]*)</td>"
)


@dataclass(frozen=True)
class TrackRow:
    track_id: str | None
    title: str
    is_feature: bool
    streams_total: int
    streams_daily: int


@dataclass(frozen=True)
class SongsPage:
    last_updated: date
    streams_total: int
    streams_as_lead: int
    streams_solo: int
    streams_as_feature: int
    streams_daily: int
    daily_as_lead: int
    daily_solo: int
    daily_as_feature: int
    tracks_total: int
    tracks_as_lead: int
    tracks_solo: int
    tracks_as_feature: int
    tracks: tuple[TrackRow, ...]


def parse_songs_page(html: str) -> SongsPage:
    flat = _flatten(html)
    summary = {label: tuple(parse_int(value) for value in values) for label, *values in _SUMMARY.findall(flat)}
    for label in ("Streams", "Daily", "Tracks"):
        if label not in summary:
            raise ParseError(f"songs page is missing the {label} summary row")
    tracks = [
        TrackRow(
            track_id=track_id or None,
            title=unescape(title).strip(),
            is_feature=bool(star),
            streams_total=parse_count(streams),
            streams_daily=parse_count(daily),
        )
        for star, track_id, title, streams, daily in _TRACK.findall(flat)
    ]
    listed = summary["Tracks"][0]
    if len(tracks) != listed:
        capped = len(tracks) == KWORB_SONG_ROW_CAP and listed > KWORB_SONG_ROW_CAP
        if not capped:
            raise ParseError(
                f"parsed {len(tracks)} tracks but the page total says {listed}"
            )
    streams, daily, track_counts = summary["Streams"], summary["Daily"], summary["Tracks"]
    return SongsPage(
        last_updated=_updated(html),
        streams_total=streams[0],
        streams_as_lead=streams[1],
        streams_solo=streams[2],
        streams_as_feature=streams[3],
        streams_daily=daily[0],
        daily_as_lead=daily[1],
        daily_solo=daily[2],
        daily_as_feature=daily[3],
        tracks_total=track_counts[0],
        tracks_as_lead=track_counts[1],
        tracks_solo=track_counts[2],
        tracks_as_feature=track_counts[3],
        tracks=tuple(tracks),
    )


_LISTENER = re.compile(
    r"<td>(\d+)</td>\s*"
    r'<td class="text"><div><a href="artist/([A-Za-z0-9]+)_songs\.html">([^<]+)</a></div></td>\s*'
    r"<td>([\d,]+)</td>\s*"
    r"<td>(-?[\d,]+)</td>\s*"
    r"<td[^>]*>(\d+)</td>\s*"
    r"<td[^>]*>([\d,]+)</td>"
)


@dataclass(frozen=True)
class ListenerRow:
    listener_rank: int
    spotify_artist_id: str
    name: str
    monthly_listeners: int
    listeners_daily_change: int
    peak_rank: int
    peak_listeners: int


def parse_listener_rows(html: str) -> dict[str, ListenerRow]:
    flat = _flatten(html)
    found: dict[str, ListenerRow] = {}
    for rank, spotify_id, name, listeners, delta, peak_rank, peak_listeners in _LISTENER.findall(flat):
        found[spotify_id] = ListenerRow(
            listener_rank=parse_int(rank),
            spotify_artist_id=spotify_id,
            name=unescape(name).strip(),
            monthly_listeners=parse_int(listeners),
            listeners_daily_change=parse_int(delta),
            peak_rank=parse_int(peak_rank),
            peak_listeners=parse_int(peak_listeners),
        )
    return found


def parse_listeners_page(html: str) -> dict[str, ListenerRow]:
    found = parse_listener_rows(html)
    if len(found) < 100:
        raise ParseError(f"listeners page parsed only {len(found)} artists; the table is probably different")
    return found


def listeners_for_peers(html: str, artists: tuple[Artist, ...]) -> dict[str, ListenerRow]:
    table = parse_listeners_page(html)
    missing = [artist.name for artist in artists if artist.spotify_artist_id not in table]
    if missing:
        raise ParseError("listeners page is missing: " + ", ".join(missing))
    return {artist.artist_key: table[artist.spotify_artist_id] for artist in artists}


_VIDEO = re.compile(
    r'<td class="text"><div>(\*\s+)?<a href="\.\./video/([^"]+)\.html">(.*?)</a></div></td>\s*'
    r"<td>([\d,]*)</td>\s*"
    r"<td>([\d,]*)</td>\s*"
    r"<td>([^<]*)</td>"
)


@dataclass(frozen=True)
class VideoRow:
    video_id: str
    title: str
    is_feature: bool
    views_total: int
    views_yesterday: int
    published_ym: str


@dataclass(frozen=True)
class YouTubePage:
    views_total: int
    daily_avg: int
    videos: tuple[VideoRow, ...]


def parse_youtube_page(html: str) -> YouTubePage:
    flat = _flatten(html)
    total = re.search(r"Total views:</td>\s*<td[^>]*>([\d,]+)</td>", flat)
    daily = re.search(r"Current daily avg:</td>\s*<td[^>]*>([\d,]+)</td>", flat)
    if not total or not daily:
        raise ParseError("YouTube page is missing total views or the daily average")
    videos = tuple(
        VideoRow(
            video_id=video_id,
            title=unescape(title).strip(),
            is_feature=bool(star),
            views_total=parse_count(views),
            views_yesterday=parse_count(yesterday),
            published_ym=published.strip(),
        )
        for star, video_id, title, views, yesterday, published in _VIDEO.findall(flat)
    )
    if not videos:
        raise ParseError("YouTube page has a header and no video rows")
    return YouTubePage(views_total=parse_int(total.group(1)), daily_avg=parse_int(daily.group(1)), videos=videos)
