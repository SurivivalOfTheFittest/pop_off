from datetime import date, timedelta

from pop_off_queens.score import percent_scores, score_panel, with_growth

PRIMARY = {
    "consumption": 0.25,
    "momentum": 0.20,
    "intensity": 0.20,
    "release_heat": 0.15,
    "catalogue": 0.10,
    "social_heat": 0.05,
}
EQUAL = {
    "consumption": 0.18,
    "momentum": 0.18,
    "intensity": 0.18,
    "release_heat": 0.18,
    "catalogue": 0.18,
    "social_heat": 0.05,
}


def _row(artist_key, streams, listeners, release_heat, youtube=None):
    return {
        "snapshot_date": date(2026, 12, 1),
        "artist_key": artist_key,
        "artist_name": artist_key,
        "role": "peer",
        "streams_daily": streams,
        "monthly_listeners": listeners,
        "release_heat": release_heat,
        "youtube_daily_avg": youtube,
        "tiktok_creations": None,
        "streams_total": 1,
        "listeners_daily_change": 0,
        "listener_rank": 1,
        "frontline_daily": 1,
        "catalogue_daily": 1,
        "frontline_tracks": 1,
        "frontline_titles": "x",
        "latest_release_title": "x",
        "latest_release_date": None,
        "youtube_views_total": None,
        "youtube_views_yesterday": None,
    }


def test_percent_scores_put_the_lowest_at_zero():
    assert percent_scores([10, 30, 20]) == [0.0, 100.0, 50.0]


def test_a_working_single_scores_up_and_missing_social_drops_for_everyone():
    rows = [
        _row("a", streams=100, listeners=100, release_heat=0.40, youtube=50),
        _row("b", streams=300, listeners=200, release_heat=0.05, youtube=None),
    ]
    scored = score_panel(rows, {"primary": PRIMARY, "equal": EQUAL})
    primary = {row["artist_key"]: row for row in scored if row["scheme"] == "primary"}
    assert primary["a"]["components_live"] == "consumption, release_heat"
    assert primary["a"]["social_heat_score"] is None
    assert primary["b"]["social_heat_score"] is None
    assert primary["a"]["intensity_score"] is None
    assert primary["a"]["release_heat_score"] == 100
    assert primary["b"]["release_heat_score"] == 0
    # A is the small day with the working single. B is the large day.
    # Live weights are consumption 0.25 and release heat 0.15.
    assert abs(primary["a"]["engagement_index"] - (100 * 0.15 / 0.40)) < 1e-9
    assert abs(primary["b"]["engagement_index"] - (100 * 0.25 / 0.40)) < 1e-9
    assert primary["b"]["index_rank"] == 1
    assert primary["a"]["index_rank"] == 2
    equal = {row["artist_key"]: row for row in scored if row["scheme"] == "equal"}
    assert equal["a"]["engagement_index"] == 50
    assert equal["b"]["engagement_index"] == 50
    assert equal["a"]["index_rank"] == 1
    assert equal["b"]["index_rank"] == 1


def test_a_blank_tiktok_single_scores_as_no_videos_and_an_unread_page_drops_it():
    counted = _row("a", streams=100, listeners=100, release_heat=0.2)
    counted["tiktok_creations"] = 1000
    counted["tiktok_sound_rows"] = 1
    no_single = _row("b", streams=300, listeners=200, release_heat=0.05)
    no_single["tiktok_creations"] = None
    no_single["tiktok_sound_rows"] = 0
    scored = score_panel([counted, no_single], {"primary": PRIMARY})
    primary = {row["artist_key"]: row for row in scored if row["scheme"] == "primary"}
    assert "social_heat" in primary["a"]["components_live"]
    assert primary["a"]["social_heat_score"] == 100
    assert primary["b"]["social_heat_score"] == 0
    assert primary["b"]["tiktok_creations"] is None

    unread = _row("b", streams=300, listeners=200, release_heat=0.05)
    unread["tiktok_creations"] = None
    unread["tiktok_sound_rows"] = 1
    dropped = score_panel([counted, unread], {"primary": PRIMARY})
    again = {row["artist_key"]: row for row in dropped if row["scheme"] == "primary"}
    assert "social_heat" not in again["a"]["components_live"]
    assert again["a"]["social_heat_score"] is None


def test_growth_uses_the_calendar_not_the_previous_row():
    day = date(2026, 12, 1)
    rows = [
        _row("a", 100, 100, 0.5),
        _row("b", 100, 100, 0.5),
    ]
    rows[0]["snapshot_date"] = day
    rows[1]["snapshot_date"] = day
    later = [
        _row("a", 150, 110, 0.5),
        _row("b", 150, 110, 0.5),
    ]
    for row in later:
        row["snapshot_date"] = day + timedelta(days=6)
    grown = with_growth(rows + later)
    by_key = {(row["artist_key"], row["snapshot_date"]): row for row in grown}
    assert by_key[("a", day + timedelta(days=6))]["streams_daily_growth_7d"] is None
    week = [
        _row("a", 150, 110, 0.5),
        _row("b", 150, 110, 0.5),
    ]
    for row in week:
        row["snapshot_date"] = day + timedelta(days=7)
    grown = with_growth(rows + week)
    found = next(row for row in grown if row["artist_key"] == "a" and row["snapshot_date"] == day + timedelta(days=7))
    assert found["streams_daily_growth_7d"] == 0.5
    assert abs(found["listeners_growth_7d"] - 0.1) < 1e-12
    assert found["streams_daily_growth_28d"] is None


def test_the_score_uses_the_larger_song_share_once():
    quiet_single = _row("a", streams=100, listeners=100, release_heat=0.01)
    quiet_single["song_share"] = 0.50
    working_single = _row("b", streams=100, listeners=100, release_heat=0.20)
    working_single["song_share"] = 0.20
    scored = {
        row["artist_key"]: row
        for row in score_panel([quiet_single, working_single], {"primary": PRIMARY})
        if row["scheme"] == "primary"
    }
    assert scored["a"]["release_heat_score"] == 100
    assert scored["b"]["release_heat_score"] == 0
    assert scored["a"]["index_rank"] == 1
