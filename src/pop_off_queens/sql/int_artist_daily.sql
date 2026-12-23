-- Artist x day inputs for the index.
-- Grain is a date that has a Kworb song-page snapshot. Wayback listener
-- history does not create a row here, because a listeners-only day cannot
-- support the composite. Release heat is null when no track matches the
-- frontline phrase, rather than zero. Song share, the number release heat
-- scores, is the larger of that single and the biggest other lead song.
-- The two are not added. A feature is not that other song. Catalogue bench
-- is the share of the day that is neither that single nor the biggest older song.

CREATE OR REPLACE VIEW int_artist_daily AS
WITH track_flags AS (
    SELECT
        t.snapshot_date,
        t.artist_key,
        t.track_title,
        t.streams_daily,
        coalesce(t.is_feature, false) AS is_feature,
        EXISTS (
            SELECT 1
            FROM frontline_rules AS rules
            WHERE rules.artist_key = t.artist_key
              AND strpos(lower(t.track_title), lower(rules.phrase)) > 0
        ) AS is_frontline
    FROM spotify_track_snapshots AS t
),
mix AS (
    SELECT
        snapshot_date,
        artist_key,
        sum(streams_daily) AS track_daily_sum,
        sum(CASE WHEN is_frontline THEN streams_daily ELSE 0 END) AS frontline_daily,
        sum(CASE WHEN NOT is_frontline THEN streams_daily ELSE 0 END) AS catalogue_daily,
        max(CASE WHEN NOT is_frontline THEN streams_daily END) AS top_catalogue_daily,
        countif(is_frontline) AS frontline_tracks,
        string_agg(
            CASE WHEN is_frontline THEN track_title END,
            ' | '
            ORDER BY streams_daily DESC
        ) AS frontline_titles
    FROM track_flags
    GROUP BY snapshot_date, artist_key
),
top_song AS (
    SELECT snapshot_date, artist_key, track_title AS top_song_title, streams_daily AS top_song_daily
    FROM (
        SELECT
            snapshot_date,
            artist_key,
            track_title,
            streams_daily,
            row_number() OVER (
                PARTITION BY snapshot_date, artist_key
                ORDER BY streams_daily DESC, track_title
            ) AS rn
        FROM track_flags
        WHERE NOT is_frontline AND NOT is_feature
    ) AS ranked
    WHERE rn = 1
),
youtube_videos AS (
    SELECT
        snapshot_date,
        artist_key,
        sum(views_yesterday) AS youtube_views_yesterday
    FROM youtube_video_snapshots
    GROUP BY snapshot_date, artist_key
),
tiktok_index AS (
    SELECT
        snapshot_date,
        artist_key,
        count(*) AS tiktok_sound_rows,
        CASE
            WHEN count(video_count) = count(*) THEN sum(video_count)
            ELSE NULL
        END AS tiktok_creations
    FROM tiktok_sound_snapshots
    GROUP BY snapshot_date, artist_key
),
index_dates AS (
    SELECT DISTINCT snapshot_date, artist_key
    FROM spotify_track_snapshots
)
SELECT
    dates.snapshot_date,
    dates.artist_key,
    dim.artist_name,
    dim.role,
    dim.spotify_artist_id,
    dim.latest_release_title,
    dim.latest_release_date,
    totals.streams_daily,
    totals.streams_total,
    listeners.monthly_listeners,
    listeners.listeners_daily_change,
    listeners.listener_rank,
    CASE
        WHEN listeners.monthly_listeners IS NULL
          OR listeners.monthly_listeners = 0
          OR totals.streams_daily IS NULL
        THEN NULL
        ELSE totals.streams_daily * 1.0 / listeners.monthly_listeners
    END AS streams_per_listener,
    mix.frontline_daily,
    mix.catalogue_daily,
    mix.track_daily_sum,
    mix.top_catalogue_daily,
    mix.frontline_tracks,
    mix.frontline_titles,
    top_song.top_song_title,
    top_song.top_song_daily,
    CASE
        WHEN mix.track_daily_sum IS NULL OR mix.track_daily_sum = 0 THEN NULL
        ELSE coalesce(top_song.top_song_daily, 0) * 1.0 / mix.track_daily_sum
    END AS top_song_share,
    CASE
        WHEN coalesce(mix.frontline_tracks, 0) = 0
          OR mix.track_daily_sum IS NULL
          OR mix.track_daily_sum = 0
        THEN NULL
        ELSE mix.frontline_daily * 1.0 / mix.track_daily_sum
    END AS release_heat,
    CASE
        WHEN coalesce(mix.frontline_tracks, 0) = 0
          OR mix.track_daily_sum IS NULL
          OR mix.track_daily_sum = 0
        THEN NULL
        ELSE greatest(
            mix.frontline_daily * 1.0 / mix.track_daily_sum,
            coalesce(top_song.top_song_daily, 0) * 1.0 / mix.track_daily_sum
        )
    END AS song_share,
    CASE
        WHEN mix.track_daily_sum IS NULL
          OR mix.track_daily_sum = 0
          OR mix.catalogue_daily IS NULL
          OR mix.top_catalogue_daily IS NULL
        THEN NULL
        ELSE (mix.catalogue_daily - mix.top_catalogue_daily) * 1.0 / mix.track_daily_sum
    END AS catalogue_bench_share,
    CASE
        WHEN coalesce(mix.frontline_tracks, 0) = 0
          OR mix.track_daily_sum IS NULL
          OR mix.track_daily_sum = 0
        THEN NULL
        ELSE mix.catalogue_daily * 1.0 / mix.track_daily_sum
    END AS catalogue_share,
    youtube.views_total AS youtube_views_total,
    youtube.daily_avg AS youtube_daily_avg,
    youtube_videos.youtube_views_yesterday,
    tiktok_index.tiktok_creations,
    coalesce(tiktok_index.tiktok_sound_rows, 0) AS tiktok_sound_rows
FROM index_dates AS dates
JOIN artist_dim AS dim
  ON dim.artist_key = dates.artist_key
LEFT JOIN spotify_artist_totals AS totals
  ON totals.snapshot_date = dates.snapshot_date
 AND totals.artist_key = dates.artist_key
LEFT JOIN spotify_listener_snapshots AS listeners
  ON listeners.snapshot_date = dates.snapshot_date
 AND listeners.artist_key = dates.artist_key
 AND listeners.source = 'kworb'
LEFT JOIN mix
  ON mix.snapshot_date = dates.snapshot_date
 AND mix.artist_key = dates.artist_key
LEFT JOIN top_song
  ON top_song.snapshot_date = dates.snapshot_date
 AND top_song.artist_key = dates.artist_key
LEFT JOIN youtube_artist_totals AS youtube
  ON youtube.snapshot_date = dates.snapshot_date
 AND youtube.artist_key = dates.artist_key
LEFT JOIN youtube_videos
  ON youtube_videos.snapshot_date = dates.snapshot_date
 AND youtube_videos.artist_key = dates.artist_key
LEFT JOIN tiktok_index
  ON tiktok_index.snapshot_date = dates.snapshot_date
 AND tiktok_index.artist_key = dates.artist_key;
