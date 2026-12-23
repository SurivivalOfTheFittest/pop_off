"""BigQuery warehouse. Raw loads replace a snapshot date. The mart is rebuilt."""

from __future__ import annotations

import os
from datetime import date, datetime, timezone
from pathlib import Path

from pop_off_queens.config import COMPONENTS, Config

MART_COLUMNS = (
    "snapshot_date",
    "artist_key",
    "artist_name",
    "role",
    "scheme",
    "engagement_index",
    "index_rank",
    "consumption_score",
    "momentum_score",
    "intensity_score",
    "release_heat_score",
    "catalogue_score",
    "social_heat_score",
    "components_live",
    "weights_used",
    "streams_daily",
    "streams_total",
    "monthly_listeners",
    "listeners_daily_change",
    "listener_rank",
    "streams_per_listener",
    "release_heat",
    "top_song_title",
    "top_song_daily",
    "top_song_share",
    "song_share",
    "catalogue_bench_share",
    "catalogue_share",
    "release_lift",
    "release_lift_start",
    "release_lift_end",
    "frontline_daily",
    "catalogue_daily",
    "frontline_tracks",
    "frontline_titles",
    "latest_release_title",
    "latest_release_date",
    "youtube_daily_avg",
    "youtube_views_total",
    "youtube_views_yesterday",
    "tiktok_creations",
)

_DATE_COLUMNS = frozenset({
    "snapshot_date",
    "latest_release_date",
    "release_lift_start",
    "release_lift_end",
    "source_updated_on",
})
_TIMESTAMP_COLUMNS = frozenset({"ingested_at", "captured_at", "logged_at"})
_BOOL_COLUMNS = frozenset({"is_feature", "is_frontline", "is_index_sound"})
_INTEGER_COLUMNS = frozenset({
    "streams_total",
    "streams_daily",
    "streams_as_lead",
    "streams_solo",
    "streams_as_feature",
    "daily_as_lead",
    "daily_solo",
    "daily_as_feature",
    "tracks_total",
    "tracks_as_lead",
    "tracks_solo",
    "tracks_as_feature",
    "monthly_listeners",
    "listeners_daily_change",
    "listener_rank",
    "peak_rank",
    "peak_listeners",
    "views_total",
    "daily_avg",
    "views_yesterday",
    "subscribers",
    "view_count",
    "video_count",
    "likes",
    "matched_sounds",
    "row_count",
    "index_rank",
    "frontline_tracks",
    "frontline_daily",
    "catalogue_daily",
    "top_song_daily",
    "youtube_daily_avg",
    "youtube_views_total",
    "youtube_views_yesterday",
    "tiktok_creations",
})
_FLOAT_COLUMNS = frozenset({
    "weight",
    "engagement_index",
    "consumption_score",
    "momentum_score",
    "intensity_score",
    "release_heat_score",
    "catalogue_score",
    "social_heat_score",
    "streams_per_listener",
    "release_heat",
    "top_song_share",
    "song_share",
    "catalogue_bench_share",
    "catalogue_share",
    "release_lift",
})

TABLE_COLUMNS = {
    "artist_dim": (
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
    "frontline_rules": ("artist_key", "phrase", "release_title"),
    "index_weights": ("scheme", "component", "weight"),
    "spotify_track_snapshots": (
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
    "spotify_artist_totals": (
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
    "spotify_listener_snapshots": (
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
    "youtube_artist_totals": (
        "snapshot_date",
        "artist_key",
        "views_total",
        "daily_avg",
        "source_url",
        "ingested_at",
        "run_id",
    ),
    "youtube_video_snapshots": (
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
    "youtube_channel_snapshots": (
        "snapshot_date",
        "artist_key",
        "channel_id",
        "subscribers",
        "view_count",
        "video_count",
        "ingested_at",
        "run_id",
    ),
    "tiktok_profile_snapshots": (
        "snapshot_date",
        "artist_key",
        "handle",
        "likes",
        "source_url",
        "ingested_at",
        "run_id",
    ),
    "tiktok_sound_snapshots": (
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
    "ingestion_log": (
        "run_id",
        "source",
        "snapshot_date",
        "status",
        "row_count",
        "detail",
        "logged_at",
    ),
}

_PARTITIONED = frozenset({
    "spotify_track_snapshots",
    "spotify_artist_totals",
    "spotify_listener_snapshots",
    "youtube_artist_totals",
    "youtube_video_snapshots",
    "youtube_channel_snapshots",
    "tiktok_profile_snapshots",
    "tiktok_sound_snapshots",
    "fct_engagement_index",
})


def project_id() -> str:
    project = os.environ.get("GOOGLE_CLOUD_PROJECT", "").strip()
    if not project:
        raise RuntimeError("GOOGLE_CLOUD_PROJECT is not set")
    return project


def dataset_name() -> str:
    return os.environ.get("BQ_DATASET", "").strip() or "pop_off_queens"


def load_dotenv(root: Path | None = None) -> None:
    """Load .env keys that are not already in the environment. Values are not logged."""
    from pop_off_queens.config import project_root

    path = (root or project_root()) / ".env"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


class Warehouse:
    def __init__(self, client, project: str, dataset: str) -> None:
        self.client = client
        self.project = project
        self.dataset = dataset

    def table_id(self, table: str) -> str:
        return f"{self.project}.{self.dataset}.{_table_name(table)}"

    def close(self) -> None:
        return None


def connect(path: Path | None = None) -> Warehouse:
    from google.cloud import bigquery

    project = project_id()
    dataset = dataset_name()
    client = bigquery.Client(project=project)
    return Warehouse(client, project, dataset)


def ensure_tables(con: Warehouse) -> None:
    from google.api_core.exceptions import NotFound
    from google.cloud import bigquery

    dataset_id = f"{con.project}.{con.dataset}"
    try:
        con.client.get_dataset(dataset_id)
    except NotFound:
        dataset = bigquery.Dataset(dataset_id)
        dataset.location = os.environ.get("BQ_LOCATION", "US")
        con.client.create_dataset(dataset)
    for table, columns in TABLE_COLUMNS.items():
        _ensure_table(con, table, columns)
    _ensure_table(con, "fct_engagement_index", MART_COLUMNS)


def replace_dim(con: Warehouse, config: Config, rules_config: Config | None = None) -> None:
    artists = [
        (
            artist.artist_key,
            artist.name,
            artist.role,
            artist.spotify_artist_id,
            artist.kworb_youtube_slug,
            artist.youtube_handle,
            artist.release.title,
            artist.release.released_on,
            artist.release.note,
        )
        for artist in config.artists
    ]
    rule_source = rules_config or config
    rules = [
        (artist.artist_key, phrase, artist.release.title)
        for artist in rule_source.artists
        for phrase in artist.release.phrases
    ]
    weights = [
        (scheme, component, config.schemes[scheme][component])
        for scheme in config.schemes
        for component in COMPONENTS
    ]
    overwrite_table(con, "artist_dim", TABLE_COLUMNS["artist_dim"], artists)
    overwrite_table(con, "frontline_rules", TABLE_COLUMNS["frontline_rules"], rules)
    overwrite_table(con, "index_weights", TABLE_COLUMNS["index_weights"], weights)


def replace_partition(
    con: Warehouse,
    table: str,
    snapshot_date: date,
    columns: tuple[str, ...],
    rows: list[tuple],
    extra_predicate: str | None = None,
    extra_params: list | None = None,
) -> None:
    """Replace the date (and optional source) . A rerun does not duplicate.

    BigQuery sandbox does not allow DML, so the day is rewritten with a load job.
    """
    kept: list[tuple] = []
    if extra_predicate:
        existing = query_dicts(
            con,
            f"SELECT * FROM `{con.table_id(table)}` WHERE snapshot_date = @snapshot_date",
            [("snapshot_date", "DATE", snapshot_date)],
        )
        for row in existing:
            if _row_matches(row, extra_predicate, extra_params or []):
                continue
            kept.append(tuple(row.get(column) for column in columns))
    _load_rows(
        con,
        table,
        columns,
        kept + list(rows),
        write_disposition="WRITE_TRUNCATE",
        partition=snapshot_date,
    )


def log_run(
    con: Warehouse,
    run_id: str,
    source: str,
    snapshot_date: date | None,
    status: str,
    row_count: int,
    detail: str,
) -> None:
    insert_rows(
        con,
        "ingestion_log",
        TABLE_COLUMNS["ingestion_log"],
        [(run_id, source, snapshot_date, status, row_count, detail, datetime.now(timezone.utc))],
    )


def rebuild_intermediate(con: Warehouse, sql_path: Path) -> None:
    sql = sql_path.read_text()
    for table in (
        "int_artist_daily",
        "frontline_rules",
        "spotify_track_snapshots",
        "youtube_video_snapshots",
        "tiktok_sound_snapshots",
        "artist_dim",
        "spotify_artist_totals",
        "spotify_listener_snapshots",
        "youtube_artist_totals",
    ):
        sql = sql.replace(f" {table} ", f" `{con.table_id(table)}` ")
        sql = sql.replace(f" {table}\n", f" `{con.table_id(table)}`\n")
        sql = sql.replace(f"VIEW {table} ", f"VIEW `{con.table_id(table)}` ")
    query(con, sql)


def read_intermediate(con: Warehouse) -> list[dict]:
    return query_dicts(
        con,
        f"SELECT * FROM `{con.table_id('int_artist_daily')}` ORDER BY snapshot_date, artist_key",
    )


def write_mart(con: Warehouse, rows: list[dict]) -> None:
    _ensure_table(con, "fct_engagement_index", MART_COLUMNS)
    payload = [tuple(row.get(column) for column in MART_COLUMNS) for row in rows]
    overwrite_table(con, "fct_engagement_index", MART_COLUMNS, payload)


def read_mart(con: Warehouse) -> list[dict]:
    return query_dicts(
        con,
        f"""
        SELECT * FROM `{con.table_id('fct_engagement_index')}`
        ORDER BY snapshot_date, scheme, index_rank, artist_key
        """,
    )


def listener_series(con: Warehouse) -> list[dict]:
    """One listener point per artist per day. A live Kworb row wins over Wayback."""
    return query_dicts(
        con,
        f"""
        SELECT snapshot_date, artist_key, monthly_listeners, listeners_daily_change,
               listener_rank, source
        FROM `{con.table_id('spotify_listener_snapshots')}`
        QUALIFY row_number() OVER (
            PARTITION BY snapshot_date, artist_key
            ORDER BY CASE source WHEN 'kworb' THEN 0 ELSE 1 END, ingested_at DESC
        ) = 1
        ORDER BY artist_key, snapshot_date
        """,
    )


def table_exists(con: Warehouse, table: str) -> bool:
    rows = query_dicts(
        con,
        f"""
        SELECT 1 AS present
        FROM `{con.project}.{con.dataset}.INFORMATION_SCHEMA.TABLES`
        WHERE table_name = @table_name
        """,
        [("table_name", "STRING", _table_name(table))],
    )
    return bool(rows)


def delete_where(con: Warehouse, table: str, predicate: str, params: list | None = None) -> None:
    """Drop matching rows by rewriting the table. Sandbox projects cannot run DML."""
    columns = TABLE_COLUMNS[_table_name(table)]
    existing = query_dicts(con, f"SELECT * FROM `{con.table_id(table)}`")
    kept = [
        tuple(row.get(column) for column in columns)
        for row in existing
        if not _row_matches(row, predicate, params or [])
    ]
    overwrite_table(con, table, columns, kept)


def insert_rows(con: Warehouse, table: str, columns: tuple[str, ...], rows: list[tuple]) -> None:
    _load_rows(con, table, columns, rows, write_disposition="WRITE_APPEND")


def overwrite_table(con: Warehouse, table: str, columns: tuple[str, ...], rows: list[tuple]) -> None:
    _load_rows(con, table, columns, rows, write_disposition="WRITE_TRUNCATE")


def _load_rows(
    con: Warehouse,
    table: str,
    columns: tuple[str, ...],
    rows: list[tuple],
    *,
    write_disposition: str,
    partition: date | None = None,
) -> None:
    from google.cloud import bigquery

    destination = con.table_id(table)
    if partition is not None:
        destination = f"{destination}${partition.strftime('%Y%m%d')}"
    payload = [_row_dict(columns, row) for row in rows]
    job = con.client.load_table_from_json(
        payload,
        destination,
        job_config=bigquery.LoadJobConfig(
            write_disposition=write_disposition,
            schema=_schema(columns),
        ),
    )
    job.result()


def query(con: Warehouse, sql: str, params: list | None = None):
    from google.cloud import bigquery

    job_config = bigquery.QueryJobConfig(
        default_dataset=bigquery.DatasetReference(con.project, con.dataset),
        query_parameters=_query_params(params or []),
    )
    job = con.client.query(sql, job_config=job_config)
    return job.result()


def query_dicts(con: Warehouse, sql: str, params: list | None = None) -> list[dict]:
    result = query(con, sql, params)
    return [dict(row.items()) for row in result]


def _ensure_table(con: Warehouse, table: str, columns: tuple[str, ...]) -> None:
    from google.api_core.exceptions import NotFound
    from google.cloud import bigquery

    table_id = con.table_id(table)
    try:
        con.client.get_table(table_id)
        return
    except NotFound:
        pass
    created = bigquery.Table(table_id, schema=_schema(columns))
    if table in _PARTITIONED:
        created.time_partitioning = bigquery.TimePartitioning(field="snapshot_date")
        created.clustering_fields = ["artist_key"]
    con.client.create_table(created)


def _schema(columns: tuple[str, ...]):
    from google.cloud import bigquery

    fields = []
    for column in columns:
        if column in _DATE_COLUMNS:
            kind = "DATE"
        elif column in _TIMESTAMP_COLUMNS:
            kind = "TIMESTAMP"
        elif column in _BOOL_COLUMNS:
            kind = "BOOL"
        elif column in _INTEGER_COLUMNS:
            kind = "INTEGER"
        elif column in _FLOAT_COLUMNS:
            kind = "FLOAT"
        else:
            kind = "STRING"
        fields.append(bigquery.SchemaField(column, kind, mode="NULLABLE"))
    return fields


def _row_dict(columns: tuple[str, ...], row: tuple) -> dict:
    ready = {}
    for column, value in zip(columns, row):
        ready[column] = _json_value(column, value)
    return ready


def _json_value(column: str, value):
    if value is None:
        return None
    if column in _DATE_COLUMNS:
        if isinstance(value, datetime):
            return value.date().isoformat()
        if isinstance(value, date):
            return value.isoformat()
        return str(value)[:10]
    if column in _TIMESTAMP_COLUMNS:
        if isinstance(value, datetime):
            return value.isoformat()
        return str(value)
    if column in _BOOL_COLUMNS:
        return bool(value)
    return value


def _query_params(params: list):
    from google.cloud import bigquery

    bound = []
    for item in params:
        if len(item) == 3:
            name, kind, value = item
        else:
            name, value = item
            kind = _infer_type(value)
        if kind == "DATE" and isinstance(value, datetime):
            value = value.date()
        bound.append(bigquery.ScalarQueryParameter(name, kind, value))
    return bound


def _rewrite_predicate(predicate: str, params: list) -> tuple[str, list]:
    """Turn DuckDB-style ? predicates into named BigQuery parameters."""
    if "?" not in predicate:
        bound = []
        for index, value in enumerate(params):
            if isinstance(value, tuple) and len(value) == 3:
                bound.append(value)
            else:
                bound.append((f"p{index}", _infer_type(value), value))
        return predicate, bound
    pieces = predicate.split("?")
    if len(pieces) - 1 != len(params):
        raise ValueError("predicate placeholder count does not match params")
    rewritten = pieces[0]
    bound = []
    for index, value in enumerate(params):
        name = f"p{index}"
        rewritten += f"@{name}" + pieces[index + 1]
        bound.append((name, _infer_type(value), value))
    return rewritten, bound


def _infer_type(value) -> str:
    if isinstance(value, bool):
        return "BOOL"
    if isinstance(value, datetime):
        return "TIMESTAMP"
    if isinstance(value, date):
        return "DATE"
    if isinstance(value, int):
        return "INT64"
    if isinstance(value, float):
        return "FLOAT64"
    return "STRING"


def _table_name(table: str) -> str:
    return table.split(".")[-1]


def _row_matches(row: dict, predicate: str, params: list) -> bool:
    text = " ".join(predicate.split())
    if text == "source = ?" and params:
        return row.get("source") == params[0]
    raise ValueError(f"unsupported predicate: {predicate}")
