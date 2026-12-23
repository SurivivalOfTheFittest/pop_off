"""The index specification.

A metric is live on a date only when every peer has a value. A component is
live when at least one of its metrics is. Missing components drop out of the
composite for the whole peer set, and the remaining configured weights are
renormalized. Nobody is scored on a private formula.

Higher is better for every scored metric. Release heat scores the larger of
the newest lead song's share and the biggest other lead song. The two are
not added, so a single that is already the hit is not counted twice. A
feature is not that other song. Catalogue is the bench: the share of the day
that is neither that single nor the biggest older song. Percentile
scores use competition rank for ties, then (rank - 1) / (n - 1), scaled to
0–100. Across a peer set this size a z-score would let one viral day decide the index.
"""

from __future__ import annotations

from datetime import date, timedelta

from pop_off_queens.lead_lag import pearson

COMPONENT_METRICS: dict[str, tuple[str, ...]] = {
    "consumption": (
        "streams_daily",
        "monthly_listeners",
        "streams_daily_growth_7d",
        "streams_daily_growth_28d",
        "listeners_growth_7d",
        "listeners_growth_28d",
    ),
    "momentum": ("listener_momentum",),
    "intensity": ("streams_per_listener",),
    "release_heat": ("song_share",),
    "catalogue": ("catalogue_bench_share",),
    "social_heat": ("youtube_daily_avg", "tiktok_creations"),
}
COMPONENT_ORDER = tuple(COMPONENT_METRICS)
GROWTH_SPECS = (
    ("streams_daily", "streams_daily_growth_7d", 7),
    ("streams_daily", "streams_daily_growth_28d", 28),
    ("monthly_listeners", "listeners_growth_7d", 7),
    ("monthly_listeners", "listeners_growth_28d", 28),
)


def growth_rate(current: float | None, prior: float | None) -> float | None:
    if current is None or prior is None or prior == 0:
        return None
    return (current - prior) / prior


def with_growth(rows: list[dict]) -> list[dict]:
    """Exact calendar lags. A gap is a missing lag, not the previous available row."""
    by_artist: dict[str, dict[date, dict]] = {}
    for row in rows:
        by_artist.setdefault(row["artist_key"], {})[row["snapshot_date"]] = row
    grown: list[dict] = []
    for row in rows:
        history = by_artist[row["artist_key"]]
        updated = dict(row)
        for source, target, days in GROWTH_SPECS:
            prior = history.get(row["snapshot_date"] - timedelta(days=days))
            updated[target] = growth_rate(
                row.get(source),
                None if prior is None else prior.get(source),
            )
        grown.append(updated)
    return grown


def percent_scores(values: list[float]) -> list[float]:
    """0 for the lowest, 100 for the highest. Ties share the minimum rank."""
    count = len(values)
    if count == 0:
        return []
    if count == 1:
        return [100.0]
    order = sorted(range(count), key=lambda index: (values[index], index))
    ranks = [0] * count
    cursor = 0
    while cursor < count:
        end = cursor
        while end + 1 < count and values[order[end + 1]] == values[order[cursor]]:
            end += 1
        rank = cursor + 1
        for position in range(cursor, end + 1):
            ranks[order[position]] = rank
        cursor = end + 1
    return [100.0 * (rank - 1) / (count - 1) for rank in ranks]


def _live_metrics(rows: list[dict]) -> dict[str, list[str]]:
    tiktok_day_observed = any(row.get("tiktok_sound_rows") for row in rows)
    live: dict[str, list[str]] = {}
    for component, metrics in COMPONENT_METRICS.items():
        usable = []
        for metric in metrics:
            if all(_is_number(_metric_value(row, metric, tiktok_day_observed)) for row in rows):
                usable.append(metric)
        if usable:
            live[component] = usable
    return live


def _metric_value(row: dict, metric: str, tiktok_day_observed: bool) -> object:
    """Value used for the percentile. The stored column is left unchanged.

    TikTok is scored on a day that has at least one stored sound. An artist
    with no single that day scores as no videos. An unread page stays missing,
    and then the metric drops for the whole set. A day with no sounds stored
    was not collected, so it does not become a column of zeros.
    """
    if metric == "song_share":
        # Rows built for a test can carry the single and omit the derived column.
        scored = row.get("song_share")
        if _is_number(scored):
            return scored
        heat = row.get("release_heat")
        top = row.get("top_song_share")
        if not _is_number(heat):
            return None
        if not _is_number(top):
            return heat
        return max(float(heat), float(top))
    value = row.get(metric)
    if metric != "tiktok_creations":
        return value
    if _is_number(value):
        return value
    if row.get("tiktok_sound_rows"):
        return None
    if tiktok_day_observed and row.get("tiktok_sound_rows") == 0:
        return 0
    return None


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _component_scores(rows: list[dict], metrics: list[str]) -> list[float]:
    tiktok_day_observed = any(row.get("tiktok_sound_rows") for row in rows)
    columns = []
    for metric in metrics:
        columns.append(
            percent_scores(
                [float(_metric_value(row, metric, tiktok_day_observed)) for row in rows]
            )
        )
    return [sum(column[index] for column in columns) / len(columns) for index in range(len(rows))]


def _rank_desc(values: list[float]) -> list[int]:
    # Ten decimals collapses a floating-point ulp so an exact tie stays a tie.
    rounded = [round(value, 10) for value in values]
    order = sorted(range(len(values)), key=lambda index: (-rounded[index], index))
    ranks = [0] * len(values)
    cursor = 0
    while cursor < len(values):
        end = cursor
        while end + 1 < len(values) and rounded[order[end + 1]] == rounded[order[cursor]]:
            end += 1
        for position in range(cursor, end + 1):
            ranks[order[position]] = cursor + 1
        cursor = end + 1
    return ranks


def score_peer_day(
    rows: list[dict],
    weights: dict[str, float],
    scheme: str,
) -> list[dict]:
    if len(rows) < 2:
        raise ValueError("the index needs a peer set, not a single artist")
    live = _live_metrics(rows)
    if not live:
        raise ValueError("no component is observed for the full peer set")
    weight_sum = sum(weights[component] for component in live)
    used = {component: weights[component] / weight_sum for component in live}
    component_values = {
        component: _component_scores(rows, metrics) for component, metrics in live.items()
    }
    indexes = []
    for index, _row in enumerate(rows):
        indexes.append(sum(used[component] * component_values[component][index] for component in live))
    ranks = _rank_desc(indexes)
    live_label = ", ".join(component for component in COMPONENT_ORDER if component in live)
    weight_label = ", ".join(
        f"{component} {used[component]:.3f}" for component in COMPONENT_ORDER if component in used
    )
    scored = []
    for index, row in enumerate(rows):
        item = dict(row)
        item["scheme"] = scheme
        item["engagement_index"] = indexes[index]
        item["index_rank"] = ranks[index]
        for component in COMPONENT_ORDER:
            values = component_values.get(component)
            item[f"{component}_score"] = None if values is None else values[index]
        item["components_live"] = live_label
        item["weights_used"] = weight_label
        item["component_weights"] = dict(used)
        scored.append(item)
    return scored


def score_panel(rows: list[dict], schemes: dict[str, dict[str, float]]) -> list[dict]:
    grown = with_growth(rows)
    by_date: dict[date, list[dict]] = {}
    for row in grown:
        by_date.setdefault(row["snapshot_date"], []).append(row)
    scored: list[dict] = []
    for snapshot_date in sorted(by_date):
        day = by_date[snapshot_date]
        for scheme, weights in schemes.items():
            scored.extend(score_peer_day(day, weights, scheme))
    return scored


def attach_momentum(metric_rows: list[dict], listener_rows: list[dict]) -> list[dict]:
    """Percent change in monthly listeners before the stream snapshot.

    The start is the first listener day every peer on that snapshot has. The
    end is the last such day strictly before the stream snapshot. A day that
    misses anyone is not an endpoint, so a partial capture cannot drop the
    component. The snapshot day's listeners are not an endpoint, and streams
    are not used. If fewer than two complete days exist, momentum is null and
    the component drops for that snapshot under the existing coverage rule.
    """
    levels = _listener_levels(listener_rows)
    peers: dict[date, set[str]] = {}
    for row in metric_rows:
        peers.setdefault(row["snapshot_date"], set()).add(row["artist_key"])
    windows: dict[date, tuple[date | None, date | None]] = {}
    for snapshot_date, keys in peers.items():
        candidate = {
            day
            for key in keys
            for day in levels.get(key, {})
            if day < snapshot_date
        }
        complete = sorted(
            day for day in candidate if all(day in levels.get(key, {}) for key in keys)
        )
        if len(complete) < 2:
            windows[snapshot_date] = (None, None)
        else:
            windows[snapshot_date] = (complete[0], complete[-1])
    for row in metric_rows:
        start, end = windows[row["snapshot_date"]]
        series = levels.get(row["artist_key"], {})
        row["momentum_start"] = start
        row["momentum_end"] = end
        start_value = series.get(start) if start is not None else None
        end_value = series.get(end) if end is not None else None
        if start_value is None or end_value is None or start_value == 0:
            row["listener_momentum"] = None
        else:
            row["listener_momentum"] = (end_value - start_value) / start_value
    return metric_rows


def attach_release_lift(
    metric_rows: list[dict],
    listener_rows: list[dict],
    releases: dict[str, date | None],
) -> list[dict]:
    """Listener change across the seven days after a day-precise release.

    The start is the last listener day strictly before the release. The end is
    the last listener day from the release through seven days later, and still
    before the stream snapshot. Month-precise dates, releases before the panel,
    and peers with no point in that week stay null. The feature is reported.
    It is not scored, because it is not observed for the whole peer set.
    """
    levels = _listener_levels(listener_rows)
    for row in metric_rows:
        released = releases.get(row["artist_key"])
        series = levels.get(row["artist_key"], {})
        snapshot = row["snapshot_date"]
        row["release_lift"] = None
        row["release_lift_start"] = None
        row["release_lift_end"] = None
        if released is None or released >= snapshot:
            continue
        pre_days = sorted(day for day in series if day < released)
        window_end = released + timedelta(days=7)
        post_days = sorted(
            day for day in series if released <= day <= window_end and day < snapshot
        )
        if not pre_days or not post_days:
            continue
        start, end = pre_days[-1], post_days[-1]
        start_value = series[start]
        if not start_value:
            continue
        row["release_lift_start"] = start
        row["release_lift_end"] = end
        row["release_lift"] = (series[end] - start_value) / start_value
    return metric_rows


def _listener_levels(listener_rows: list[dict]) -> dict[str, dict[date, int]]:
    """One listener level per artist per day. A live Kworb row beats Wayback."""
    preference = {"kworb": 0, "wayback": 1}
    chosen: dict[tuple[str, date], tuple[int, int]] = {}
    for row in listener_rows:
        key = (row["artist_key"], row["snapshot_date"])
        rank = preference.get(row.get("source"), 0)
        current = chosen.get(key)
        if current is None or rank < current[0]:
            chosen[key] = (rank, row["monthly_listeners"])
    levels: dict[str, dict[date, int]] = {}
    for (artist_key, day), (_rank, value) in chosen.items():
        levels.setdefault(artist_key, {})[day] = value
    return levels


def momentum_alignment(rows: list[dict]) -> dict:
    """Describe whether pre-snapshot momentum lines up with the stream day.

    The predictor is listener momentum, and the momentum-only percentile of it.
    The full engagement index is not read: it contains the same day's streams.
    """
    usable = [
        row
        for row in rows
        if isinstance(row.get("listener_momentum"), (int, float))
        and isinstance(row.get("streams_daily"), (int, float))
        and isinstance(row.get("monthly_listeners"), (int, float))
        and row["monthly_listeners"]
    ]
    if len(usable) < 3 or len(usable) != len(rows):
        return {"status": "not_estimable", "n": len(rows), "uses_engagement_index": False}
    momentum = [float(row["listener_momentum"]) for row in usable]
    streams = [float(row["streams_daily"]) for row in usable]
    intensity = [row["streams_daily"] / row["monthly_listeners"] for row in usable]
    momentum_score = percent_scores(momentum)
    stream_median = _median(streams)
    intensity_median = _median(intensity)
    momentum_median = _median(momentum)
    top = [index for index, value in enumerate(momentum) if value > momentum_median]
    return {
        "status": "descriptive",
        "n": len(usable),
        "uses_engagement_index": False,
        "predictor": "listener_momentum",
        "momentum_vs_streams_pearson": pearson(momentum, streams),
        "momentum_vs_streams_spearman": pearson(_midranks(momentum), _midranks(streams)),
        "momentum_vs_intensity_pearson": pearson(momentum, intensity),
        "momentum_vs_intensity_spearman": pearson(_midranks(momentum), _midranks(intensity)),
        "momentum_score_vs_streams_spearman": pearson(_midranks(momentum_score), _midranks(streams)),
        "momentum_score_vs_intensity_spearman": pearson(_midranks(momentum_score), _midranks(intensity)),
        "top_momentum_n": len(top),
        "top_momentum_also_high_streams": sum(streams[index] > stream_median for index in top),
        "top_momentum_also_high_intensity": sum(intensity[index] > intensity_median for index in top),
    }


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2


def _midranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda index: values[index])
    ranks = [0.0] * len(values)
    cursor = 0
    while cursor < len(values):
        end = cursor
        while end + 1 < len(values) and values[order[end + 1]] == values[order[cursor]]:
            end += 1
        average = (cursor + 1 + end + 1) / 2
        for position in range(cursor, end + 1):
            ranks[order[position]] = average
        cursor = end + 1
    return ranks
