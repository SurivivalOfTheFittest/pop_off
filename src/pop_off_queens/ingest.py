"""Pull the peer set from Kworb, then the optional sources."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

from pop_off_queens.config import Config
from pop_off_queens.frontline import resolve_frontlines
from pop_off_queens.http_client import HttpCache
from pop_off_queens.optional_sources import fetch_youtube_channels
from pop_off_queens.parse_kworb import (
    parse_songs_page,
    parse_youtube_page,
    title_is_frontline,
    listeners_for_peers,
)
from pop_off_queens.tiktok import fetch_profile_likes, fill_sound_counts, load_sound_rows
from pop_off_queens.warehouse import (
    connect,
    delete_where,
    ensure_tables,
    insert_rows,
    log_run,
    replace_dim,
    replace_partition,
)
from pop_off_queens.wayback import LISTENERS_URL, wayback_listener_rows

log = logging.getLogger(__name__)


def ingest(config: Config, *, refresh: bool = False, include_wayback: bool = True) -> dict:
    run_id = uuid.uuid4().hex[:12]
    cache = HttpCache(config.root / "data" / "http_cache")
    now = datetime.now(timezone.utc)
    fetched = []
    for artist in config.artists:
        html = cache.get(artist.songs_url, refresh=refresh)
        fetched.append((artist, parse_songs_page(html)))
    # Spotify is a lookup for this run only. The payload is discarded after
    # the matching phrase is chosen. Saved config keeps the release date.
    looked_up = resolve_frontlines(config, fetched)
    pages = []
    for artist, parsed in fetched:
        artist = looked_up.artist(artist.artist_key)
        matched = [track for track in parsed.tracks if title_is_frontline(track.title, artist.release.phrases)]
        if not matched:
            raise RuntimeError(
                f"{artist.name}: no track title contains {artist.release.phrases}. "
                "Release heat would drop out for the whole peer set."
            )
        log.info(
            "%s updated %s, %s tracks, frontline %s",
            artist.name,
            parsed.last_updated,
            len(parsed.tracks),
            "; ".join(track.title for track in matched),
        )
        pages.append((artist, parsed))

    updated_dates = sorted({parsed.last_updated for _, parsed in pages})
    snapshot = updated_dates[-1]
    if len(updated_dates) != 1:
        detail = ", ".join(f"{artist.name} {parsed.last_updated.isoformat()}" for artist, parsed in pages)
        log.warning(
            "Kworb song pages are not on one date (%s). The index date is %s, the newest. "
            "Each row keeps its own source_updated_on.",
            detail,
            snapshot,
        )

    listeners_html = cache.get(LISTENERS_URL, refresh=refresh)
    listeners = listeners_for_peers(listeners_html, config.artists)

    youtube_pages = []
    for artist in config.artists:
        if artist.youtube_url is None:
            log.info("%s has no Kworb YouTube page; social heat will not be universal", artist.name)
            continue
        html = cache.get(artist.youtube_url, refresh=refresh)
        youtube_pages.append((artist, parse_youtube_page(html)))

    con = connect()
    try:
        ensure_tables(con)
        replace_dim(con, config, rules_config=looked_up)
        _load_songs(con, pages, snapshot, now, run_id)
        _load_listeners(con, listeners, snapshot, now, run_id)
        _load_youtube(con, youtube_pages, snapshot, now, run_id)
        channels = fetch_youtube_channels(config, snapshot, run_id)
        replace_partition(
            con,
            "youtube_channel_snapshots",
            snapshot,
            (
                "snapshot_date",
                "artist_key",
                "channel_id",
                "subscribers",
                "view_count",
                "video_count",
                "ingested_at",
                "run_id",
            ),
            channels,
        )
        sound_rows = fill_sound_counts(load_sound_rows(config, snapshot, now, run_id))
        replace_partition(
            con,
            "tiktok_sound_snapshots",
            snapshot,
            (
                "snapshot_date",
                "artist_key",
                "track_title",
                "is_frontline",
                "is_index_sound",
                "sound_id",
                "sound_title",
                "sound_author",
                "video_count",
                "matched_sounds",
                "source_url",
                "ingested_at",
                "run_id",
            ),
            sound_rows,
        )
        profile_rows = [
            (snapshot, artist_key, handle, likes, f"https://www.tiktok.com/@{handle}", now, run_id)
            for artist_key, handle, likes in fetch_profile_likes(config)
        ]
        replace_partition(
            con,
            "tiktok_profile_snapshots",
            snapshot,
            (
                "snapshot_date",
                "artist_key",
                "handle",
                "likes",
                "source_url",
                "ingested_at",
                "run_id",
            ),
            profile_rows,
        )
        log_run(
            con,
            run_id,
            "tiktok_profiles",
            snapshot,
            "ok",
            len(profile_rows),
            f"{len(profile_rows)} profile like counts",
        )
        counted = sum(1 for row in sound_rows if row[8] is not None)
        log_run(
            con,
            run_id,
            "tiktok",
            snapshot,
            "ok",
            counted,
            f"{counted} of {len(sound_rows)} recent singles have a page count",
        )
        wayback_count = 0
        if include_wayback:
            wayback_rows = wayback_listener_rows(config, cache, run_id)
            # A blank fetch must not wipe captures already in the warehouse.
            # The cloud job starts with an empty disk cache every night.
            if wayback_rows:
                delete_where(con, "spotify_listener_snapshots", "source = ?", ["wayback"])
                insert_rows(
                    con,
                    "spotify_listener_snapshots",
                    (
                        "snapshot_date",
                        "artist_key",
                        "spotify_artist_id",
                        "monthly_listeners",
                        "listeners_daily_change",
                        "listener_rank",
                        "peak_rank",
                        "peak_listeners",
                        "source",
                        "source_url",
                        "captured_at",
                        "ingested_at",
                        "run_id",
                    ),
                    wayback_rows,
                )
            else:
                log.warning("wayback returned no rows; kept the captures already stored")
            wayback_count = len(wayback_rows)
            log_run(con, run_id, "wayback_listeners", None, "ok", wayback_count, "replaced wayback source")
        log_run(con, run_id, "kworb", snapshot, "ok", len(pages), "song, listener, and youtube snapshots")
    finally:
        con.close()

    return {
        "run_id": run_id,
        "snapshot_date": snapshot,
        "artists": len(pages),
        "wayback_rows": wayback_count if include_wayback else 0,
    }


def _load_songs(con, pages, snapshot, now, run_id) -> None:
    totals = []
    tracks = []
    for artist, parsed in pages:
        totals.append(
            (
                snapshot,
                artist.artist_key,
                parsed.streams_total,
                parsed.streams_as_lead,
                parsed.streams_solo,
                parsed.streams_as_feature,
                parsed.streams_daily,
                parsed.daily_as_lead,
                parsed.daily_solo,
                parsed.daily_as_feature,
                parsed.tracks_total,
                parsed.tracks_as_lead,
                parsed.tracks_solo,
                parsed.tracks_as_feature,
                parsed.last_updated,
                artist.songs_url,
                now,
                run_id,
            )
        )
        for track in parsed.tracks:
            tracks.append(
                (
                    snapshot,
                    artist.artist_key,
                    track.track_id,
                    track.title,
                    track.is_feature,
                    track.streams_total,
                    track.streams_daily,
                    artist.songs_url,
                    parsed.last_updated,
                    now,
                    run_id,
                )
            )
    replace_partition(
        con,
        "spotify_artist_totals",
        snapshot,
        (
            "snapshot_date",
            "artist_key",
            "streams_total",
            "streams_as_lead",
            "streams_solo",
            "streams_as_feature",
            "streams_daily",
            "daily_as_lead",
            "daily_solo",
            "daily_as_feature",
            "tracks_total",
            "tracks_as_lead",
            "tracks_solo",
            "tracks_as_feature",
            "source_updated_on",
            "source_url",
            "ingested_at",
            "run_id",
        ),
        totals,
    )
    replace_partition(
        con,
        "spotify_track_snapshots",
        snapshot,
        (
            "snapshot_date",
            "artist_key",
            "track_id",
            "track_title",
            "is_feature",
            "streams_total",
            "streams_daily",
            "source_url",
            "source_updated_on",
            "ingested_at",
            "run_id",
        ),
        tracks,
    )


def _load_listeners(con, listeners, snapshot, now, run_id) -> None:
    rows = [
        (
            snapshot,
            artist_key,
            row.spotify_artist_id,
            row.monthly_listeners,
            row.listeners_daily_change,
            row.listener_rank,
            row.peak_rank,
            row.peak_listeners,
            "kworb",
            LISTENERS_URL,
            None,
            now,
            run_id,
        )
        for artist_key, row in listeners.items()
    ]
    replace_partition(
        con,
        "spotify_listener_snapshots",
        snapshot,
        (
            "snapshot_date",
            "artist_key",
            "spotify_artist_id",
            "monthly_listeners",
            "listeners_daily_change",
            "listener_rank",
            "peak_rank",
            "peak_listeners",
            "source",
            "source_url",
            "captured_at",
            "ingested_at",
            "run_id",
        ),
        rows,
        extra_predicate="source = ?",
        extra_params=["kworb"],
    )


def _load_youtube(con, pages, snapshot, now, run_id) -> None:
    totals = []
    videos = []
    for artist, parsed in pages:
        totals.append(
            (
                snapshot,
                artist.artist_key,
                parsed.views_total,
                parsed.daily_avg,
                artist.youtube_url,
                now,
                run_id,
            )
        )
        for video in parsed.videos:
            videos.append(
                (
                    snapshot,
                    artist.artist_key,
                    video.video_id,
                    video.title,
                    video.is_feature,
                    video.views_total,
                    video.views_yesterday,
                    video.published_ym,
                    artist.youtube_url,
                    now,
                    run_id,
                )
            )
    replace_partition(
        con,
        "youtube_artist_totals",
        snapshot,
        (
            "snapshot_date",
            "artist_key",
            "views_total",
            "daily_avg",
            "source_url",
            "ingested_at",
            "run_id",
        ),
        totals,
    )
    replace_partition(
        con,
        "youtube_video_snapshots",
        snapshot,
        (
            "snapshot_date",
            "artist_key",
            "video_id",
            "video_title",
            "is_feature",
            "views_total",
            "views_yesterday",
            "published_ym",
            "source_url",
            "ingested_at",
            "run_id",
        ),
        videos,
    )
