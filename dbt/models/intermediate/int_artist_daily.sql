{{ config(materialized='view') }}

-- Same grain and rules as src/pop_off_queens/sql/int_artist_daily.sql.
-- The Python scorer and this model are checked against each other on every run.

with track_flags as (
    select
        tracks.snapshot_date,
        tracks.artist_key,
        tracks.track_title,
        tracks.streams_daily,
        coalesce(tracks.is_feature, false) as is_feature,
        exists (
            select 1
            from {{ ref('stg_frontline_rules') }} as rules
            where rules.artist_key = tracks.artist_key
              and strpos(lower(tracks.track_title), lower(rules.phrase)) > 0
        ) as is_frontline
    from {{ ref('stg_spotify_tracks') }} as tracks
),
mix as (
    select
        snapshot_date,
        artist_key,
        sum(streams_daily) as track_daily_sum,
        sum(case when is_frontline then streams_daily else 0 end) as frontline_daily,
        sum(case when not is_frontline then streams_daily else 0 end) as catalogue_daily,
        max(case when not is_frontline then streams_daily end) as top_catalogue_daily,
        countif(is_frontline) as frontline_tracks,
        string_agg(
            case when is_frontline then track_title end,
            ' | '
            order by streams_daily desc
        ) as frontline_titles
    from track_flags
    group by snapshot_date, artist_key
),
top_song as (
    select snapshot_date, artist_key, track_title as top_song_title, streams_daily as top_song_daily
    from (
        select
            snapshot_date,
            artist_key,
            track_title,
            streams_daily,
            row_number() over (
                partition by snapshot_date, artist_key
                order by streams_daily desc, track_title
            ) as rn
        from track_flags
        where not is_frontline and not is_feature
    ) as ranked
    where rn = 1
),
youtube_videos as (
    select
        snapshot_date,
        artist_key,
        sum(views_yesterday) as youtube_views_yesterday
    from {{ ref('stg_youtube_videos') }}
    group by snapshot_date, artist_key
),
tiktok_index as (
    select
        snapshot_date,
        artist_key,
        count(*) as tiktok_sound_rows,
        case
            when count(video_count) = count(*) then sum(video_count)
            else null
        end as tiktok_creations
    from {{ ref('stg_tiktok_sounds') }}
    group by snapshot_date, artist_key
),
index_dates as (
    select distinct snapshot_date, artist_key
    from {{ ref('stg_spotify_tracks') }}
)
select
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
    case
        when listeners.monthly_listeners is null
          or listeners.monthly_listeners = 0
          or totals.streams_daily is null
        then null
        else totals.streams_daily * 1.0 / listeners.monthly_listeners
    end as streams_per_listener,
    mix.frontline_daily,
    mix.catalogue_daily,
    mix.track_daily_sum,
    mix.top_catalogue_daily,
    mix.frontline_tracks,
    mix.frontline_titles,
    top_song.top_song_title,
    top_song.top_song_daily,
    case
        when mix.track_daily_sum is null or mix.track_daily_sum = 0 then null
        else coalesce(top_song.top_song_daily, 0) * 1.0 / mix.track_daily_sum
    end as top_song_share,
    case
        when coalesce(mix.frontline_tracks, 0) = 0
          or mix.track_daily_sum is null
          or mix.track_daily_sum = 0
        then null
        else mix.frontline_daily * 1.0 / mix.track_daily_sum
    end as release_heat,
    case
        when coalesce(mix.frontline_tracks, 0) = 0
          or mix.track_daily_sum is null
          or mix.track_daily_sum = 0
        then null
        else greatest(
            mix.frontline_daily * 1.0 / mix.track_daily_sum,
            coalesce(top_song.top_song_daily, 0) * 1.0 / mix.track_daily_sum
        )
    end as song_share,
    case
        when mix.track_daily_sum is null
          or mix.track_daily_sum = 0
          or mix.catalogue_daily is null
          or mix.top_catalogue_daily is null
        then null
        else (mix.catalogue_daily - mix.top_catalogue_daily) * 1.0 / mix.track_daily_sum
    end as catalogue_bench_share,
    case
        when coalesce(mix.frontline_tracks, 0) = 0
          or mix.track_daily_sum is null
          or mix.track_daily_sum = 0
        then null
        else mix.catalogue_daily * 1.0 / mix.track_daily_sum
    end as catalogue_share,
    youtube.views_total as youtube_views_total,
    youtube.daily_avg as youtube_daily_avg,
    youtube_videos.youtube_views_yesterday,
    tiktok_index.tiktok_creations,
    coalesce(tiktok_index.tiktok_sound_rows, 0) as tiktok_sound_rows
from index_dates as dates
join {{ ref('stg_artist_dim') }} as dim
  on dim.artist_key = dates.artist_key
left join {{ ref('stg_spotify_artist_totals') }} as totals
  on totals.snapshot_date = dates.snapshot_date
 and totals.artist_key = dates.artist_key
left join {{ ref('stg_spotify_listeners') }} as listeners
  on listeners.snapshot_date = dates.snapshot_date
 and listeners.artist_key = dates.artist_key
 and listeners.source = 'kworb'
left join mix
  on mix.snapshot_date = dates.snapshot_date
 and mix.artist_key = dates.artist_key
left join top_song
  on top_song.snapshot_date = dates.snapshot_date
 and top_song.artist_key = dates.artist_key
left join {{ ref('stg_youtube_artist') }} as youtube
  on youtube.snapshot_date = dates.snapshot_date
 and youtube.artist_key = dates.artist_key
left join youtube_videos
  on youtube_videos.snapshot_date = dates.snapshot_date
 and youtube_videos.artist_key = dates.artist_key
left join tiktok_index
  on tiktok_index.snapshot_date = dates.snapshot_date
 and tiktok_index.artist_key = dates.artist_key
