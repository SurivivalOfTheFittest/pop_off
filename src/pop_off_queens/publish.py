"""Write the aggregate brief. Raw track rows stay in the warehouse."""

from __future__ import annotations

import csv
import json
from datetime import date, datetime
from pathlib import Path

from pop_off_queens.config import Config
from pop_off_queens.dashboard import render_pages, render_static_pages

DAILY_PAGES = ("index.html", "sounds.html")
STATIC_PAGES = ("methodology.html", "about.html")
from pop_off_queens.lead_lag import lead_lag_report
from pop_off_queens.score import momentum_alignment
from pop_off_queens.warehouse import MART_COLUMNS, connect, listener_series, query_dicts, table_exists


def _jsonable(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def publish(config: Config, scored: list[dict]) -> Path:
    con = connect()
    try:
        listeners = listener_series(con)
        names = {artist.artist_key: artist.name for artist in config.artists}
        for row in listeners:
            row["artist_name"] = names.get(row["artist_key"], row["artist_key"])
        snapshot_dates = sorted({row["snapshot_date"] for row in scored})
        snapshot = snapshot_dates[-1]
        sounds = _sound_rows(con, snapshot)
        profile_likes = _profile_likes(con, snapshot)
    finally:
        con.close()

    primary = [row for row in scored if row["scheme"] == "primary" and row["snapshot_date"] == snapshot]
    for row in primary:
        likes, handle = profile_likes.get(row["artist_key"], (None, None))
        row["tiktok_likes"] = likes
        row["tiktok_handle"] = handle
    out_dir = config.root / "dashboard"
    out_dir.mkdir(parents=True, exist_ok=True)
    html_path = out_dir / "index.html"
    pages = render_pages(primary, listeners, sounds)
    for name in DAILY_PAGES:
        (out_dir / name).write_text(pages[name], encoding="utf-8")

    payload = {
        "snapshot_date": snapshot.isoformat(),
        "lead_lag": lead_lag_report(scored),
        "momentum_alignment": momentum_alignment(primary),
        "index": [{key: _jsonable(row.get(key)) for key in MART_COLUMNS} for row in scored if row["snapshot_date"] == snapshot],
        "listener_series": [
            {key: _jsonable(value) for key, value in row.items()} for row in listeners
        ],
        "tiktok_sounds": sounds,
    }
    (out_dir / "latest_index.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    _write_csv(out_dir / "engagement_index.csv", primary)
    return html_path


def publish_static(config: Config) -> list[Path]:
    """Rewrite Methodology and About. Daily runs leave these pages alone."""
    out_dir = config.root / "dashboard"
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, html in render_static_pages().items():
        path = out_dir / name
        path.write_text(html, encoding="utf-8")
        written.append(path)
    return written


def _profile_likes(con, snapshot: date) -> dict[str, tuple[int, str]]:
    if not table_exists(con, "tiktok_profile_snapshots"):
        return {}
    rows = query_dicts(
        con,
        f"""
        SELECT artist_key, likes, handle
        FROM `{con.table_id('tiktok_profile_snapshots')}`
        WHERE snapshot_date = @snapshot_date AND likes IS NOT NULL AND handle IS NOT NULL
        """,
        [("snapshot_date", "DATE", snapshot)],
    )
    return {row["artist_key"]: (int(row["likes"]), row["handle"]) for row in rows}


def _sound_rows(con, snapshot: date) -> list[dict]:
    if not table_exists(con, "tiktok_sound_snapshots"):
        return []
    return query_dicts(
        con,
        f"""
        SELECT artist_key, track_title, is_frontline, is_index_sound, sound_title,
               sound_author, video_count, matched_sounds, source_url
        FROM `{con.table_id('tiktok_sound_snapshots')}`
        WHERE snapshot_date = @snapshot_date
        ORDER BY artist_key, track_title
        """,
        [("snapshot_date", "DATE", snapshot)],
    )


def _write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(MART_COLUMNS), extrasaction="ignore")
        writer.writeheader()
        for row in sorted(rows, key=lambda item: item["index_rank"]):
            writer.writerow({column: _jsonable(row.get(column)) for column in MART_COLUMNS})
