from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from pop_off_queens.score import score_panel
from pop_off_queens.warehouse import (
    TABLE_COLUMNS,
    connect,
    ensure_tables,
    insert_rows,
    load_dotenv,
    overwrite_table,
    query,
    read_intermediate,
    rebuild_intermediate,
    replace_partition,
)

SQL = Path(__file__).resolve().parents[1] / "src" / "pop_off_queens" / "sql" / "int_artist_daily.sql"
DAY = date(2026, 12, 1)
NOW = datetime(2026, 12, 2, tzinfo=timezone.utc)
TEST_DATASET = "pop_off_queens_test"


def _credentials_ready() -> bool:
    load_dotenv()
    import os

    if not os.environ.get("GOOGLE_CLOUD_PROJECT"):
        return False
    adc = Path.home() / ".config" / "gcloud" / "application_default_credentials.json"
    return adc.exists() or bool(os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"))


pytestmark = pytest.mark.skipif(
    not _credentials_ready(),
    reason="BigQuery warehouse tests need GOOGLE_CLOUD_PROJECT and application-default credentials",
)


def _db():
    import os

    os.environ["BQ_DATASET"] = TEST_DATASET
    con = connect()
    ensure_tables(con)
    for table in (
        "artist_dim",
        "frontline_rules",
        "spotify_track_snapshots",
        "spotify_artist_totals",
        "spotify_listener_snapshots",
        "tiktok_sound_snapshots",
        "youtube_artist_totals",
        "youtube_video_snapshots",
    ):
        overwrite_table(con, table, TABLE_COLUMNS[table], [])
    insert_rows(
        con,
        "artist_dim",
        (
            "artist_key",
            "artist_name",
            "role",
            "spotify_artist_id",
            "kworb_youtube_slug",
            "youtube_handle",
            "latest_release_title",
            "latest_release_date",
            "latest_release_note",
        ),
        [
            ("a", "A", "peer", "a" * 22, None, None, "Sweet", DAY, ""),
            ("b", "B", "peer", "b" * 22, "b", None, "Housewife", DAY, ""),
        ],
    )
    insert_rows(
        con,
        "frontline_rules",
        ("artist_key", "phrase", "release_title"),
        [("a", "sweet like candy", "Sweet"), ("b", "housewife", "Housewife")],
    )
    return con


def _track(artist, title, daily):
    return (DAY, artist, None, title, False, daily, daily, "http://example", DAY, NOW, "run")


def test_loyalty_share_ignores_unrelated_titles_and_wayback_listeners():
    con = _db()
    tracks = [
        _track("a", "Sweet Like Candy", 10),
        _track("a", "Havana", 50),
        _track("a", "Never Be the Same", 40),
        _track("b", "Housewife", 80),
        _track("b", "greedy", 20),
        _track("a", "ballad of a homeschooled girl", 0),
    ]
    insert_rows(
        con,
        "spotify_track_snapshots",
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
    insert_rows(
        con,
        "spotify_artist_totals",
        ("snapshot_date", "artist_key", "streams_daily", "streams_total", "ingested_at", "run_id"),
        [(DAY, "a", 100, 1000, NOW, "run"), (DAY, "b", 300, 1000, NOW, "run")],
    )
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
        [
            (DAY, "a", "a" * 22, 100, 1, 1, 1, 100, "kworb", "", None, NOW, "run"),
            (DAY, "b", "b" * 22, 200, -5, 2, 1, 200, "kworb", "", None, NOW, "run"),
            (date(2026, 11, 1), "a", "a" * 22, 50, 0, 1, 1, 50, "wayback", "", NOW, NOW, "run"),
        ],
    )
    rebuild_intermediate(con, SQL)
    rows = {row["artist_key"]: row for row in read_intermediate(con)}
    assert abs(rows["a"]["release_heat"] - 0.1) < 1e-9
    assert abs(rows["b"]["release_heat"] - 0.8) < 1e-9
    assert rows["a"]["top_song_title"] == "Havana"
    assert abs(rows["a"]["top_song_share"] - 0.5) < 1e-9
    assert abs(rows["a"]["song_share"] - 0.5) < 1e-9
    assert rows["b"]["top_song_title"] == "greedy"
    assert abs(rows["b"]["song_share"] - 0.8) < 1e-9
    assert abs(rows["a"]["catalogue_bench_share"] - 0.4) < 1e-9
    assert abs(rows["b"]["catalogue_bench_share"] - 0.0) < 1e-9
    assert abs(rows["a"]["catalogue_share"] - 0.9) < 1e-9
    assert abs(rows["a"]["streams_per_listener"] - 1.0) < 1e-9
    assert abs(rows["b"]["streams_per_listener"] - 1.5) < 1e-9
    assert rows["a"]["monthly_listeners"] == 100
    assert "Sweet Like Candy" in rows["a"]["frontline_titles"]
    assert "Havana" not in (rows["a"]["frontline_titles"] or "")
    scored = score_panel(list(rows.values()), {"primary": {
        "consumption": 0.25,
        "momentum": 0.20,
        "intensity": 0.20,
        "release_heat": 0.15,
        "catalogue": 0.10,
        "social_heat": 0.05,
    }})
    by_artist = {row["artist_key"]: row for row in scored}
    assert by_artist["a"]["components_live"] == "consumption, intensity, release_heat, catalogue"
    live = 0.25 + 0.20 + 0.15 + 0.10
    assert abs(by_artist["a"]["engagement_index"] - (100 * 0.10 / live)) < 1e-6
    assert abs(by_artist["b"]["engagement_index"] - (100 * (0.25 + 0.20 + 0.15) / live)) < 1e-6
    assert by_artist["b"]["index_rank"] == 1
    assert by_artist["a"]["release_heat_score"] == 0
    assert by_artist["b"]["release_heat_score"] == 100
    assert rows["a"]["tiktok_creations"] is None


def test_recent_singles_sum_and_a_blank_page_stays_blank():
    con = _db()
    insert_rows(
        con,
        "spotify_track_snapshots",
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
        [_track("a", "Sweet Like Candy", 10), _track("b", "Housewife", 80)],
    )
    insert_rows(
        con,
        "spotify_artist_totals",
        ("snapshot_date", "artist_key", "streams_daily", "ingested_at", "run_id"),
        [(DAY, "a", 10, NOW, "run"), (DAY, "b", 80, NOW, "run")],
    )
    insert_rows(
        con,
        "tiktok_sound_snapshots",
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
        [
            (DAY, "a", "Sweet Like Candy", True, True, "1", "Sweet Like Candy", "A", 1000, 1, "http://candy", NOW, "run"),
            (DAY, "a", "Second Single", True, True, "2", "Second Single", "A", 50, 1, "http://second", NOW, "run"),
            (DAY, "b", "Housewife", True, True, "3", "Housewife", "B", 10, 1, "http://b", NOW, "run"),
            (DAY, "b", "Other Single", True, True, "4", "Other Single", "B", None, 0, None, NOW, "run"),
        ],
    )
    rebuild_intermediate(con, SQL)
    got = {row["artist_key"]: row for row in read_intermediate(con)}
    assert got["a"]["tiktok_creations"] == 1050
    assert got["b"]["tiktok_creations"] is None


def test_reloading_a_snapshot_does_not_duplicate_it():
    con = _db()
    columns = (
        "snapshot_date", "artist_key", "track_id", "track_title", "is_feature",
        "streams_total", "streams_daily", "source_url", "source_updated_on", "ingested_at", "run_id",
    )
    replace_partition(con, "spotify_track_snapshots", DAY, columns, [_track("a", "Sweet Like Candy", 10)])
    replace_partition(con, "spotify_track_snapshots", DAY, columns, [_track("a", "Sweet Like Candy", 12)])
    rows = query(
        con,
        f"SELECT count(*) AS n, max(streams_daily) AS daily FROM `{con.table_id('spotify_track_snapshots')}`",
    )
    got = list(rows)[0]
    assert got["n"] == 1
    assert got["daily"] == 12


def test_top_song_skips_a_feature_and_keeps_the_larger_share():
    con = _db()
    feature = (DAY, "a", None, "Senorita", True, 90, 90, "http://example", DAY, NOW, "run")
    insert_rows(
        con,
        "spotify_track_snapshots",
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
        [
            _track("a", "Sweet Like Candy", 10),
            feature,
            _track("a", "Havana", 30),
            _track("b", "Housewife", 80),
            _track("b", "greedy", 5),
        ],
    )
    rebuild_intermediate(con, SQL)
    rows = {row["artist_key"]: row for row in read_intermediate(con)}
    assert rows["a"]["top_song_title"] == "Havana"
    assert abs(rows["a"]["top_song_share"] - 30 / 130) < 1e-9
    assert abs(rows["a"]["song_share"] - 30 / 130) < 1e-9
    assert abs(rows["b"]["release_heat"] - 80 / 85) < 1e-9
    assert abs(rows["b"]["song_share"] - 80 / 85) < 1e-9
