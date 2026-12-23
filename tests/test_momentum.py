from datetime import date

from pop_off_queens.score import (
    attach_momentum,
    attach_release_lift,
    momentum_alignment,
    score_peer_day,
)

PRIMARY = {
    "consumption": 0.25,
    "momentum": 0.20,
    "intensity": 0.20,
    "release_heat": 0.15,
    "catalogue": 0.10,
    "social_heat": 0.05,
}

START = date(2026, 11, 1)
END = date(2026, 11, 27)
SNAPSHOT = date(2026, 12, 2)


def _listeners():
    return [
        {"artist_key": "a", "snapshot_date": START, "monthly_listeners": 100, "source": "wayback"},
        {"artist_key": "a", "snapshot_date": END, "monthly_listeners": 110, "source": "wayback"},
        {"artist_key": "a", "snapshot_date": SNAPSHOT, "monthly_listeners": 200, "source": "kworb"},
        {"artist_key": "b", "snapshot_date": START, "monthly_listeners": 200, "source": "wayback"},
        {"artist_key": "b", "snapshot_date": END, "monthly_listeners": 180, "source": "wayback"},
        {"artist_key": "b", "snapshot_date": SNAPSHOT, "monthly_listeners": 50, "source": "kworb"},
    ]


def _metric(artist_key, streams, listeners, release_heat=None):
    return {
        "snapshot_date": SNAPSHOT,
        "artist_key": artist_key,
        "artist_name": artist_key,
        "role": "peer",
        "streams_daily": streams,
        "monthly_listeners": listeners,
        "release_heat": release_heat,
        "catalogue_bench_share": None,
        "streams_per_listener": None,
        "youtube_daily_avg": None,
        "tiktok_creations": None,
    }


def test_momentum_uses_the_window_before_the_stream_day():
    rows = [_metric("a", 10, 200, 0.5), _metric("b", 30, 50, 0.4)]
    attach_momentum(rows, _listeners())
    by_artist = {row["artist_key"]: row for row in rows}
    assert by_artist["a"]["momentum_start"] == START
    assert by_artist["a"]["momentum_end"] == END
    assert by_artist["a"]["listener_momentum"] == 0.10
    assert by_artist["b"]["listener_momentum"] == -0.10


def test_a_later_partial_day_is_not_the_endpoint():
    later = date(2026, 12, 1)
    listeners = _listeners() + [
        {"artist_key": "a", "snapshot_date": later, "monthly_listeners": 150, "source": "kworb"},
    ]
    rows = [_metric("a", 10, 200, 0.5), _metric("b", 30, 50, 0.4)]
    attach_momentum(rows, listeners)
    by_artist = {row["artist_key"]: row for row in rows}
    assert by_artist["a"]["momentum_end"] == END
    assert by_artist["b"]["momentum_end"] == END
    assert by_artist["a"]["listener_momentum"] == 0.10
    assert by_artist["b"]["listener_momentum"] == -0.10


def test_a_missing_endpoint_drops_momentum_for_everyone():
    listeners = [row for row in _listeners() if not (row["artist_key"] == "b" and row["snapshot_date"] == START)]
    rows = [
        _metric("a", 30, 200, 0.9),
        _metric("b", 20, 100, 0.5),
        _metric("c", 10, 50, 0.1),
    ]
    listeners.append({"artist_key": "c", "snapshot_date": START, "monthly_listeners": 80, "source": "wayback"})
    listeners.append({"artist_key": "c", "snapshot_date": END, "monthly_listeners": 90, "source": "wayback"})
    attach_momentum(rows, listeners)
    scored = score_peer_day(rows, PRIMARY, "primary")
    assert all(row["listener_momentum"] is None or row["artist_key"] != "b" for row in rows)
    assert rows[1]["listener_momentum"] is None
    assert all("momentum" not in row["components_live"].split(", ") for row in scored)
    assert all(row["momentum_score"] is None for row in scored)


def test_alignment_does_not_use_the_same_day_index():
    rows = [
        _metric("a", 10, 100, 0.5),
        _metric("b", 20, 100, 0.5),
        _metric("c", 30, 100, 0.5),
    ]
    rows[0]["listener_momentum"] = 0.30
    rows[1]["listener_momentum"] = 0.20
    rows[2]["listener_momentum"] = 0.10
    for row in rows:
        row["engagement_index"] = row["streams_daily"]
    first = momentum_alignment(rows)
    for row in rows:
        row["engagement_index"] = -row["streams_daily"]
    second = momentum_alignment(rows)
    assert first["uses_engagement_index"] is False
    assert first["predictor"] == "listener_momentum"
    assert first["momentum_vs_streams_spearman"] < 0
    assert first["momentum_score_vs_streams_spearman"] == first["momentum_vs_streams_spearman"]
    assert second["momentum_vs_streams_spearman"] == first["momentum_vs_streams_spearman"]
    assert second["momentum_vs_intensity_spearman"] == first["momentum_vs_intensity_spearman"]


def test_release_lift_uses_the_week_and_is_not_scored():
    release = date(2026, 11, 20)
    listeners = [
        {"artist_key": "a", "snapshot_date": date(2026, 11, 16), "monthly_listeners": 100, "source": "wayback"},
        {"artist_key": "a", "snapshot_date": date(2026, 11, 22), "monthly_listeners": 110, "source": "wayback"},
        {"artist_key": "a", "snapshot_date": date(2026, 11, 30), "monthly_listeners": 180, "source": "wayback"},
        {"artist_key": "b", "snapshot_date": date(2026, 11, 16), "monthly_listeners": 100, "source": "wayback"},
        {"artist_key": "b", "snapshot_date": date(2026, 11, 22), "monthly_listeners": 90, "source": "wayback"},
    ]
    rows = [_metric("a", 10, 100), _metric("b", 10, 100)]
    attach_release_lift(rows, listeners, {"a": release, "b": None})
    assert rows[0]["release_lift_start"] == date(2026, 11, 16)
    assert rows[0]["release_lift_end"] == date(2026, 11, 22)
    assert abs(rows[0]["release_lift"] - 0.10) < 1e-12
    assert rows[1]["release_lift"] is None
    scored = score_peer_day(rows, PRIMARY, "primary")
    assert scored[0]["components_live"] == "consumption"
    assert scored[0]["engagement_index"] == scored[1]["engagement_index"]
