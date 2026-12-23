"""Lead-lag of index changes against later streaming changes.

Published result on a short panel is "not estimable". The correlation helper
is tested on a synthetic series where the index leads streams by 7 days,
so the method is real before the warehouse has the history.
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import date


def pearson(xs: list[float], ys: list[float]) -> float | None:
    count = len(xs)
    if count != len(ys) or count < 3:
        return None
    mean_x = sum(xs) / count
    mean_y = sum(ys) / count
    diff_x = [value - mean_x for value in xs]
    diff_y = [value - mean_y for value in ys]
    denom_x = math.sqrt(sum(value * value for value in diff_x))
    denom_y = math.sqrt(sum(value * value for value in diff_y))
    if denom_x == 0 or denom_y == 0:
        return None
    return sum(left * right for left, right in zip(diff_x, diff_y)) / (denom_x * denom_y)


def _changes(series: list[tuple[date, float]]) -> list[tuple[date, float]]:
    ordered = sorted(series)
    changes = []
    for (previous_date, previous), (current_date, current) in zip(ordered, ordered[1:]):
        if (current_date - previous_date).days == 1:
            changes.append((current_date, current - previous))
    return changes


def stacked_correlation(
    panels: dict[str, list[tuple[date, float]]],
    outcomes: dict[str, list[tuple[date, float]]],
    lag: int,
) -> dict:
    """Correlation of an index change on day t with a stream change on day t+lag.

    Series are differenced within artist, and only across consecutive dates.
    Levels are not pooled: a large artist would dominate a correlation of levels.
    """
    xs: list[float] = []
    ys: list[float] = []
    for artist_key, index_series in panels.items():
        outcome = outcomes.get(artist_key) or []
        index_changes = dict(_changes(index_series))
        outcome_changes = dict(_changes(outcome))
        for current_date, change in index_changes.items():
            later = current_date.fromordinal(current_date.toordinal() + lag)
            if later in outcome_changes:
                xs.append(change)
                ys.append(outcome_changes[later])
    coefficient = pearson(xs, ys)
    return {"lag_days": lag, "n_pairs": len(xs), "pearson_r": coefficient}


def lead_lag_report(rows: list[dict], lags: tuple[int, ...] = (3, 7, 14)) -> dict:
    primary = [row for row in rows if row["scheme"] == "primary"]
    dates = sorted({row["snapshot_date"] for row in primary})
    if len(dates) < 8:
        return {
            "status": "not_estimable",
            "n_snapshot_dates": len(dates),
            "lags": list(lags),
            "reason": (
                "The test needs consecutive daily index and stream changes, "
                "then 3, 7, and 14 day lags. One cross-section cannot lead anything. "
                "The result will be written here once the panel is long enough, including if it is null."
            ),
        }
    index_panels: dict[str, list[tuple[date, float]]] = defaultdict(list)
    stream_panels: dict[str, list[tuple[date, float]]] = defaultdict(list)
    social_panels: dict[str, list[tuple[date, float]]] = defaultdict(list)
    for row in primary:
        index_panels[row["artist_key"]].append((row["snapshot_date"], float(row["engagement_index"])))
        if row.get("streams_daily") is not None:
            stream_panels[row["artist_key"]].append((row["snapshot_date"], float(row["streams_daily"])))
        if row.get("social_heat_score") is not None:
            social_panels[row["artist_key"]].append((row["snapshot_date"], float(row["social_heat_score"])))
    return {
        "status": "estimated",
        "n_snapshot_dates": len(dates),
        "index_vs_later_streams": [stacked_correlation(index_panels, stream_panels, lag) for lag in lags],
        "social_heat_vs_later_streams": [
            stacked_correlation(social_panels, stream_panels, lag) for lag in lags
        ]
        if social_panels
        else [],
        "note": (
            "Pearson r of within-artist daily changes. A positive lag means the index "
            "move comes first. This is a description of the panel, not a causal claim."
        ),
    }
