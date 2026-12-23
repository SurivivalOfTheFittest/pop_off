from datetime import date, timedelta

from pop_off_queens.lead_lag import lead_lag_report, stacked_correlation


def test_short_panel_is_not_estimable():
    rows = [
        {
            "scheme": "primary",
            "snapshot_date": date(2026, 12, 1),
            "artist_key": "a",
            "engagement_index": 50,
            "streams_daily": 10,
            "social_heat_score": None,
        }
    ]
    report = lead_lag_report(rows)
    assert report["status"] == "not_estimable"
    assert report["n_snapshot_dates"] == 1


def test_synthetic_series_peaks_at_a_seven_day_lead():
    start = date(2026, 1, 1)
    dates = [start + timedelta(days=offset) for offset in range(40)]
    index_level = [0.0]
    for day_number in range(1, 40):
        index_level.append(index_level[-1] + ((day_number % 5) - 2))
    stream_level = [0.0]
    for day_number in range(1, 40):
        if day_number >= 8:
            change = index_level[day_number - 7] - index_level[day_number - 8]
        else:
            change = 0.0
        stream_level.append(stream_level[-1] + change)
    panels = {"a": list(zip(dates, index_level))}
    outcomes = {"a": list(zip(dates, stream_level))}
    by_lag = {item["lag_days"]: item for item in (
        stacked_correlation(panels, outcomes, 3),
        stacked_correlation(panels, outcomes, 7),
        stacked_correlation(panels, outcomes, 14),
    )}
    assert by_lag[7]["pearson_r"] > 0.99
    assert by_lag[7]["pearson_r"] > by_lag[3]["pearson_r"]
    assert by_lag[7]["pearson_r"] > by_lag[14]["pearson_r"]
