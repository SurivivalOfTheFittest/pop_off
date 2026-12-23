"""Daily run, score, and dashboard publish."""

from __future__ import annotations

import argparse
import logging

from pop_off_queens.config import load_config
from pop_off_queens.ingest import ingest
from pop_off_queens.pipeline import build_mart
from pop_off_queens.publish import publish, publish_static
from pop_off_queens.warehouse import load_dotenv


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Artist Audience Engagement Index")
    parser.add_argument("command", nargs="?", default="run", choices=("run", "ingest", "score", "report", "static"))
    parser.add_argument("--refresh", action="store_true", help="Ignore today's HTTP cache and fetch again")
    parser.add_argument("--no-wayback", action="store_true", help="Skip archived listener history")
    parser.add_argument("--skip-dbt", action="store_true", help="Write the mart from the Python scorer only")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    load_dotenv()
    config = load_config()

    if args.command == "static":
        for path in publish_static(config):
            logging.info("wrote %s", path)
        return 0
    if args.command in {"run", "ingest"}:
        summary = ingest(config, refresh=args.refresh, include_wayback=not args.no_wayback)
        logging.info("ingested snapshot %s run %s", summary["snapshot_date"], summary["run_id"])
    if args.command in {"run", "score", "report"}:
        scored = build_mart(config, run_dbt=not args.skip_dbt)
        _print_ranking(scored)
        if args.command in {"run", "report"}:
            path = publish(config, scored)
            logging.info("wrote %s", path)
    return 0


def _print_ranking(scored: list[dict]) -> None:
    dates = sorted({row["snapshot_date"] for row in scored})
    if not dates:
        print("No index rows.")
        return
    snapshot = dates[-1]
    print(f"\nEngagement index  {snapshot}  (primary weights, missing components dropped)")
    header = (
        f"{'rk':>3}  {'artist':<22} {'index':>7}  {'cons':>6}  {'mom':>6}  "
        f"{'inten':>6}  {'heat':>6}  {'bench':>6}  {'soc':>6}  {'single':>8}"
    )
    print(header)
    rows = [row for row in scored if row["scheme"] == "primary" and row["snapshot_date"] == snapshot]
    for row in sorted(rows, key=lambda item: item["index_rank"]):
        share = row.get("release_heat")
        share_text = "—" if share is None else f"{share * 100:7.1f}%"
        print(
            f"{row['index_rank']:>3}  {row['artist_name']:<22} {row['engagement_index']:7.1f}  "
            f"{_cell(row['consumption_score'])}  {_cell(row['momentum_score'])}  "
            f"{_cell(row.get('intensity_score'))}  {_cell(row.get('release_heat_score'))}  "
            f"{_cell(row.get('catalogue_score'))}  {_cell(row.get('social_heat_score'))}  {share_text}"
        )
    live = rows[0]["components_live"] if rows else ""
    print(f"live components: {live}")
    sounds = [row for row in rows if isinstance(row.get("tiktok_creations"), int)]
    if sounds:
        print("\nTikTok videos on singles from the past four months")
        for row in sorted(sounds, key=lambda item: (-item["tiktok_creations"], item["artist_name"])):
            print(f"  {row['artist_name']:<22} {row['tiktok_creations']:>12,}")
    print()


def _cell(value) -> str:
    return f"{'—':>6}" if value is None else f"{value:6.1f}"


if __name__ == "__main__":
    raise SystemExit(main())
