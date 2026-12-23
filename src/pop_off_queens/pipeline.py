"""Score the warehouse and, when dbt is installed, check it against the dbt mart."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

from pop_off_queens.config import Config, write_weight_seed
from pop_off_queens.score import attach_momentum, attach_release_lift, score_panel
from pop_off_queens.warehouse import (
    connect,
    dataset_name,
    ensure_tables,
    listener_series,
    project_id,
    read_intermediate,
    read_mart,
    rebuild_intermediate,
    write_mart,
)

log = logging.getLogger(__name__)

COMPARE_FIELDS = (
    "engagement_index",
    "index_rank",
    "consumption_score",
    "momentum_score",
    "intensity_score",
    "release_heat_score",
    "catalogue_score",
    "social_heat_score",
)


def build_mart(config: Config, *, run_dbt: bool = True) -> list[dict]:
    write_weight_seed(config)
    sql_path = Path(__file__).resolve().parent / "sql" / "int_artist_daily.sql"
    con = connect()
    try:
        ensure_tables(con)
        rebuild_intermediate(con, sql_path)
        rows = read_intermediate(con)
        listeners = listener_series(con)
        attach_momentum(rows, listeners)
        releases = {
            artist.artist_key: artist.release.released_on
            if artist.release.date_precision == "day"
            else None
            for artist in config.artists
        }
        attach_release_lift(rows, listeners, releases)
        scored = score_panel(rows, config.schemes)
        write_mart(con, scored)
    finally:
        con.close()

    if run_dbt:
        status = run_dbt_build(config.root / "dbt")
        if status == "ran":
            con = connect()
            try:
                dbt_rows = read_mart(con)
            finally:
                con.close()
            mismatches = compare_scores(scored, dbt_rows)
            if mismatches:
                preview = "; ".join(mismatches[:8])
                raise RuntimeError(f"dbt mart does not match the tested scorer: {preview}")
            log.info("dbt mart matches the tested scorer on %s rows", len(scored))
        elif status == "missing":
            log.info("dbt is not installed; the mart was written by the Python scorer")
        else:
            raise RuntimeError("dbt build failed; see the log above")
    log.info("mart is %s.%s.fct_engagement_index", project_id(), dataset_name())
    return scored


def run_dbt_build(dbt_dir: Path) -> str:
    binary = Path(sys.executable).parent / "dbt"
    if not binary.exists():
        found = shutil.which("dbt")
        if not found:
            return "missing"
        binary = Path(found)
    env = os.environ.copy()
    env["DO_NOT_TRACK"] = "1"
    env["DBT_SEND_ANONYMOUS_USAGE_STATS"] = "false"
    completed = subprocess.run(
        [str(binary), "build", "--project-dir", str(dbt_dir), "--profiles-dir", str(dbt_dir)],
        cwd=dbt_dir,
        env=env,
        check=False,
    )
    return "ran" if completed.returncode == 0 else "failed"


def compare_scores(python_rows: list[dict], dbt_rows: list[dict], tol: float = 1e-4) -> list[str]:
    def key(row: dict) -> tuple:
        return (str(row["snapshot_date"]), row["artist_key"], row["scheme"])

    left = {key(row): row for row in python_rows}
    right = {key(row): row for row in dbt_rows}
    problems = []
    if set(left) != set(right):
        problems.append(f"keys differ: python {len(left)} dbt {len(right)}")
    for item in sorted(set(left) & set(right)):
        for field in COMPARE_FIELDS:
            a = left[item][field]
            b = right[item][field]
            if a is None and b is None:
                continue
            if a is None or b is None or abs(float(a) - float(b)) > tol:
                problems.append(f"{item} {field}: python={a} dbt={b}")
    return problems
