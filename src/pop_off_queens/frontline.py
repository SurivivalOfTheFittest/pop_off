"""Pick each artist's single from Spotify, then keep it only if Kworb lists it.

The lookup stays in memory for this run. The Spotify payload is discarded
afterwards. The phrase in config/artists.yml is the fallback when Spotify is
unavailable. The rule is the same for every artist: the newest song where she
is the lead, skipping remixes, lives, demos, and any later copy of an older
title. The top song is not chosen here.
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, replace
from datetime import date
from html import unescape
from pathlib import Path

from pop_off_queens.config import Artist, Config, Release
from pop_off_queens.http_client import USER_AGENT
from pop_off_queens.optional_sources import _spotify_token

log = logging.getLogger(__name__)

_PAREN = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_NON_SONG = re.compile(
    r"\b(?:live|demo|remix|re-mix|remaster(?:ed)?|commentary|interlude|skit|"
    r"instrumental|karaoke|nightcore|a\s*cappella|acapella|sped\s*up|slowed|"
    r"visuali[sz]er|outro|intro|monologue|voice\s*memo|radio\s*edit|"
    r"extended(?:\s+(?:mix|version))?)\b",
    re.I,
)
NOTE = "Newest lead song on Spotify whose title is on the Kworb page."
_RECENT_RELEASES = 20
_TRACK_FETCHES = 4
_SEARCHES = 8


class SpotifyQuota(RuntimeError):
    pass
_GROUP_RANK = {"single": 2, "album": 1, "appears_on": 0}


@dataclass(frozen=True)
class CatalogTrack:
    title: str
    released_on: date
    precision: str
    album_name: str
    album_group: str
    album_artist_ids: tuple[str, ...]
    artist_ids: tuple[str, ...]
    disc: int
    track_number: int


@dataclass(frozen=True)
class FrontlineChoice:
    title: str
    released_on: date
    precision: str
    phrase: str
    matched_title: str


def core_title(title: str) -> str:
    text = _PAREN.sub(" ", unescape(title).casefold())
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def choose_frontline(
    artist_id: str,
    tracks: list[CatalogTrack],
    kworb_titles: list[str],
) -> FrontlineChoice | None:
    """Newest original lead song that is already a title on the Kworb page."""
    lead = [track for track in tracks if _is_lead(artist_id, track) and _is_song(track)]
    earliest: dict[str, date] = {}
    for track in lead:
        core = core_title(track.title)
        if not core:
            continue
        current = earliest.get(core)
        if current is None or track.released_on < current:
            earliest[core] = track.released_on
    originals = [
        track
        for track in lead
        if core_title(track.title) and track.released_on == earliest[core_title(track.title)]
    ]
    matched: list[tuple[CatalogTrack, str, str]] = []
    for track in originals:
        phrase, kworb_title = _phrase_on_page(track.title, kworb_titles)
        if phrase is None or kworb_title is None:
            continue
        matched.append((track, phrase, kworb_title))
    if not matched:
        return None
    track, phrase, kworb_title = max(matched, key=lambda item: _rank(item[0]))
    return FrontlineChoice(
        title=track.title,
        released_on=track.released_on,
        precision=track.precision,
        phrase=phrase,
        matched_title=kworb_title,
    )


def resolve_frontlines(
    config: Config,
    pages: list[tuple],
) -> Config:
    """Look up the current single from Spotify for this run only.

    Pages are (artist, parsed songs page). The Spotify payload is not written
    to disk, config, or the warehouse.
    """
    client_id = os.environ.get("SPOTIFY_CLIENT_ID", "").strip()
    secret = os.environ.get("SPOTIFY_CLIENT_SECRET", "").strip()
    _discard_spotify_cache(config.root / "data" / "http_cache" / "spotify")
    if not client_id or not secret:
        log.info("single phrases stay as saved: Spotify credentials are not set")
        return config
    token = _spotify_token(client_id, secret)
    lookup = SpotifyLookup(token)
    titles = {artist.artist_key: [track.title for track in parsed.tracks] for artist, parsed in pages}
    chosen: list[Artist] = []
    try:
        for artist in config.artists:
            kworb_titles = titles.get(artist.artist_key, [])
            try:
                tracks = fetch_catalog(artist.spotify_artist_id, lookup)
                tracks = stamp_original_dates(
                    tracks,
                    artist.spotify_artist_id,
                    artist.name,
                    kworb_titles,
                    lookup,
                )
                choice = choose_frontline(artist.spotify_artist_id, tracks, kworb_titles)
            except SpotifyQuota as exc:
                log.warning("Spotify quota is spent. Remaining single phrases stay as saved: %s", exc)
                chosen.extend(config.artists[len(chosen) :])
                break
            except Exception as exc:  # noqa: BLE001 — one artist keeps the saved phrase
                log.warning("%s single phrase stays as saved: %s", artist.name, exc)
                chosen.append(artist)
                continue
            if choice is None:
                log.info("%s single phrase stays as saved: no newer lead song is on the Kworb page", artist.name)
                chosen.append(artist)
                continue
            release = Release(
                title=choice.matched_title,
                released_on=artist.release.released_on,
                date_precision=artist.release.date_precision,
                phrases=(choice.phrase,),
                note=NOTE,
            )
            log.info(
                "%s single phrase %r, on the page as %s",
                artist.name,
                choice.phrase,
                choice.matched_title,
            )
            chosen.append(replace(artist, release=release))
    finally:
        lookup.discard()
        _discard_spotify_cache(config.root / "data" / "http_cache" / "spotify")
    return replace(config, artists=tuple(chosen))


class SpotifyLookup:
    """In-memory Spotify GET cache for one run. Nothing is written to disk."""

    def __init__(self, token: str) -> None:
        self.token = token
        self._payloads: dict[str, dict] = {}

    def get(self, url: str, *, retried: bool = False) -> dict:
        cached = self._payloads.get(url)
        if cached is not None:
            return cached
        request = urllib.request.Request(
            url,
            headers={"Authorization": f"Bearer {self.token}", "User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                wait = int(exc.headers.get("Retry-After") or "2")
                if wait > 60:
                    raise SpotifyQuota(f"retry after {wait} seconds") from exc
                if not retried:
                    time.sleep(wait)
                    return self.get(url, retried=True)
            detail = exc.read().decode("utf-8", errors="replace")[:180]
            raise RuntimeError(f"spotify {exc.code}: {detail}") from exc
        payload = json.loads(body)
        self._payloads[url] = payload
        time.sleep(0.05)
        return payload

    def discard(self) -> None:
        self._payloads.clear()
        self.token = ""


def _discard_spotify_cache(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
        log.info("discarded leftover Spotify cache at %s", path)


def fetch_catalog(artist_id: str, lookup: SpotifyLookup) -> list[CatalogTrack]:
    """Recent releases only. One album list, then track lists for the newest few."""
    albums = _dedupe(
        _list_albums(
            artist_id,
            "album,single,appears_on",
            lookup,
            limit=_RECENT_RELEASES,
        )
    )
    dates = sorted({found for album in albums if (found := _album_date(album))}, reverse=True)
    recent = set(dates[:3])
    fetches = 0
    tracks: list[CatalogTrack] = []
    for album in albums:
        released = _album_date(album)
        if released is None or not album.get("id"):
            continue
        total = int(album.get("total_tracks") or 1)
        group = str(album.get("album_group") or album.get("album_type") or "")
        album_artists = tuple(item.get("id", "") for item in album.get("artists") or [] if item.get("id"))
        items: list[dict] | None = None
        if total > 1 and released in recent and fetches < _TRACK_FETCHES:
            items = _list_tracks(str(album["id"]), lookup)
            fetches += 1
        elif total == 1:
            items = [
                {
                    "name": album.get("name") or "",
                    "artists": album.get("artists") or [],
                    "disc_number": 1,
                    "track_number": 1,
                }
            ]
        if not items:
            continue
        precision = str(album.get("release_date_precision") or "day")
        for item in items:
            artist_ids = tuple(entry.get("id", "") for entry in item.get("artists") or [] if entry.get("id"))
            tracks.append(
                CatalogTrack(
                    title=str(item.get("name") or ""),
                    released_on=released,
                    precision=precision,
                    album_name=str(album.get("name") or ""),
                    album_group=group,
                    album_artist_ids=album_artists,
                    artist_ids=artist_ids,
                    disc=int(item.get("disc_number") or 1),
                    track_number=int(item.get("track_number") or 1),
                )
            )
    return tracks


def stamp_original_dates(
    tracks: list[CatalogTrack],
    artist_id: str,
    artist_name: str,
    kworb_titles: list[str],
    lookup: SpotifyLookup,
) -> list[CatalogTrack]:
    """A later listing of the same title keeps the earliest release date."""
    leads = [track for track in tracks if _is_lead(artist_id, track) and _is_song(track)]
    leads.sort(key=_rank, reverse=True)
    earliest_by_core: dict[str, date] = {}
    for track in leads:
        core = core_title(track.title)
        if not core or core in earliest_by_core:
            continue
        if _phrase_on_page(track.title, kworb_titles)[0] is None:
            continue
        if len(earliest_by_core) >= _SEARCHES:
            break
        found = _earliest_release(track.title, artist_name, artist_id, lookup)
        earliest_by_core[core] = found or track.released_on
        if earliest_by_core[core] >= track.released_on:
            break
    if not earliest_by_core:
        return tracks
    stamped: list[CatalogTrack] = []
    for track in tracks:
        earliest = earliest_by_core.get(core_title(track.title))
        if earliest is not None and earliest < track.released_on:
            stamped.append(replace(track, released_on=earliest, precision="day"))
        else:
            stamped.append(track)
    return stamped


def _is_lead(artist_id: str, track: CatalogTrack) -> bool:
    if not track.artist_ids:
        return False
    if track.artist_ids[0] == artist_id:
        return True
    return (
        track.album_group in {"album", "single"}
        and bool(track.album_artist_ids)
        and track.album_artist_ids[0] == artist_id
        and artist_id in track.artist_ids
    )


def _is_song(track: CatalogTrack) -> bool:
    if _NON_SONG.search(track.title):
        return False
    core = core_title(track.title)
    return bool(core) and core not in {"intro", "outro", "interlude", "skit"}


def _rank(track: CatalogTrack) -> tuple:
    title_track = 1 if core_title(track.title) == core_title(track.album_name) else 0
    return (
        track.released_on,
        _GROUP_RANK.get(track.album_group, 0),
        title_track,
        -track.disc,
        -track.track_number,
        core_title(track.title),
    )


def _phrase_on_page(spotify_title: str, kworb_titles: list[str]) -> tuple[str | None, str | None]:
    want = core_title(spotify_title)
    if not want:
        return None, None
    hits = [title for title in kworb_titles if _same_song(want, core_title(title))]
    if not hits:
        return None, None
    hits.sort(key=lambda title: (core_title(title) != want, len(title)))
    for title in hits:
        raw = " ".join(unescape(title).casefold().split())
        stripped = literal_phrase(title)
        for phrase in (stripped, raw):
            if phrase and _phrase_is_specific(phrase, want, kworb_titles):
                return phrase, title
    return None, None


def literal_phrase(title: str) -> str:
    raw = " ".join(unescape(title).casefold().split())
    stripped = " ".join(_PAREN.sub(" ", raw).split())
    if stripped and stripped in raw:
        return stripped
    return raw


def _same_song(want: str, found: str) -> bool:
    if not want or not found:
        return False
    if want == found or want in found:
        return True
    return found in want and len(found) >= min(len(want), 8)


def _phrase_is_specific(phrase: str, want: str, titles: list[str]) -> bool:
    hits = [title for title in titles if phrase in unescape(title).casefold()]
    if not hits:
        return False
    return all(_same_song(want, core_title(title)) for title in hits)


def _album_date(album: dict) -> date | None:
    value = str(album.get("release_date") or "")
    precision = str(album.get("release_date_precision") or "")
    try:
        if precision == "day" and len(value) >= 10:
            return date.fromisoformat(value[:10])
        if precision == "month" and len(value) >= 7:
            year, month = value[:7].split("-")
            return date(int(year), int(month), 1)
        if precision == "year" and len(value) >= 4:
            return date(int(value[:4]), 1, 1)
    except ValueError:
        return None
    return None


def _dedupe(albums: list[dict]) -> list[dict]:
    seen: set[str] = set()
    chosen = []
    for album in albums:
        album_id = album.get("id")
        if not album_id or album_id in seen:
            continue
        seen.add(album_id)
        chosen.append(album)
    return chosen


def _list_albums(
    artist_id: str,
    groups: str,
    lookup: SpotifyLookup,
    *,
    limit: int,
) -> list[dict]:
    query = urllib.parse.urlencode({"include_groups": groups, "limit": min(limit, 50)})
    url = f"https://api.spotify.com/v1/artists/{artist_id}/albums?{query}"
    albums: list[dict] = []
    while url and len(albums) < limit:
        payload = lookup.get(url)
        albums.extend(item for item in payload.get("items") or [] if isinstance(item, dict))
        url = payload.get("next")
    return albums[:limit]


def _list_tracks(album_id: str, lookup: SpotifyLookup) -> list[dict]:
    url = f"https://api.spotify.com/v1/albums/{album_id}/tracks?limit=50"
    tracks: list[dict] = []
    while url:
        payload = lookup.get(url)
        tracks.extend(item for item in payload.get("items") or [] if isinstance(item, dict))
        url = payload.get("next")
    return tracks


def _earliest_release(
    title: str,
    artist_name: str,
    artist_id: str,
    lookup: SpotifyLookup,
) -> date | None:
    query = urllib.parse.urlencode(
        {"q": f'track:"{title}" artist:"{artist_name}"', "type": "track", "limit": 10}
    )
    payload = lookup.get(f"https://api.spotify.com/v1/search?{query}")
    dates: list[date] = []
    for item in ((payload.get("tracks") or {}).get("items") or []):
        if not isinstance(item, dict):
            continue
        if artist_id not in {entry.get("id") for entry in item.get("artists") or []}:
            continue
        if not _same_song(core_title(title), core_title(str(item.get("name") or ""))):
            continue
        album = item.get("album") or {}
        if str(album.get("album_type") or "") == "compilation":
            continue
        found = _album_date(album)
        if found is not None:
            dates.append(found)
    return min(dates) if dates else None

