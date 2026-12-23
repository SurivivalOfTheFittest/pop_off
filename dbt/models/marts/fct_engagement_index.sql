{{ config(materialized='table') }}

-- Percentile composite. A metric is live only when every peer has a value.
-- TikTok is the exception on a collected day: no single in the window scores as no videos.
-- Weights of live components are renormalized. This is the dbt twin of score.py.

with base as (
    select * from {{ ref('int_artist_daily') }}
),
listener_points as (
    select snapshot_date, artist_key, monthly_listeners
    from (
        select
            snapshot_date,
            artist_key,
            monthly_listeners,
            row_number() over (
                partition by snapshot_date, artist_key
                order by case when source = 'kworb' then 0 else 1 end
            ) as rn
        from {{ ref('stg_spotify_listeners') }}
    )
    where rn = 1
),
momentum_bounds as (
    select
        covered.index_date as snapshot_date,
        min(covered.listener_date) as momentum_start,
        max(covered.listener_date) as momentum_end
    from (
        select
            peers.snapshot_date as index_date,
            points.snapshot_date as listener_date
        from (select distinct snapshot_date, artist_key from base) as peers
        inner join (
            select snapshot_date, count(distinct artist_key) as peer_count
            from base
            group by snapshot_date
        ) as counts
          on counts.snapshot_date = peers.snapshot_date
        inner join listener_points as points
          on points.artist_key = peers.artist_key
         and points.snapshot_date < peers.snapshot_date
        group by peers.snapshot_date, points.snapshot_date, counts.peer_count
        having count(distinct peers.artist_key) = counts.peer_count
    ) as covered
    group by covered.index_date
),
momentum as (
    select
        bounds.snapshot_date,
        start_row.artist_key,
        case
            when start_row.monthly_listeners is null
              or start_row.monthly_listeners = 0
              or end_row.monthly_listeners is null
            then null
            else (end_row.monthly_listeners - start_row.monthly_listeners) * 1.0
                 / start_row.monthly_listeners
        end as listener_momentum
    from momentum_bounds as bounds
    inner join listener_points as start_row
      on start_row.snapshot_date = bounds.momentum_start
    inner join listener_points as end_row
      on end_row.snapshot_date = bounds.momentum_end
     and end_row.artist_key = start_row.artist_key
    where bounds.momentum_start < bounds.momentum_end
),
grown as (
    select
        base.*,
        momentum.listener_momentum,
        case
            when prior_7.streams_daily is null or prior_7.streams_daily = 0 then null
            else (base.streams_daily - prior_7.streams_daily) * 1.0 / prior_7.streams_daily
        end as streams_daily_growth_7d,
        case
            when prior_28.streams_daily is null or prior_28.streams_daily = 0 then null
            else (base.streams_daily - prior_28.streams_daily) * 1.0 / prior_28.streams_daily
        end as streams_daily_growth_28d,
        case
            when prior_7.monthly_listeners is null or prior_7.monthly_listeners = 0 then null
            else (base.monthly_listeners - prior_7.monthly_listeners) * 1.0 / prior_7.monthly_listeners
        end as listeners_growth_7d,
        case
            when prior_28.monthly_listeners is null or prior_28.monthly_listeners = 0 then null
            else (base.monthly_listeners - prior_28.monthly_listeners) * 1.0 / prior_28.monthly_listeners
        end as listeners_growth_28d
    from base
    left join momentum
      on momentum.snapshot_date = base.snapshot_date
     and momentum.artist_key = base.artist_key
    left join base as prior_7
      on prior_7.artist_key = base.artist_key
     and prior_7.snapshot_date = date_sub(base.snapshot_date, interval 7 day)
    left join base as prior_28
      on prior_28.artist_key = base.artist_key
     and prior_28.snapshot_date = date_sub(base.snapshot_date, interval 28 day)
),
metrics as (
    select snapshot_date, artist_key, 'consumption' as component, 'streams_daily' as metric, cast(streams_daily as float64) as value from grown
    union all
    select snapshot_date, artist_key, 'consumption', 'monthly_listeners', cast(monthly_listeners as float64) from grown
    union all
    select snapshot_date, artist_key, 'consumption', 'streams_daily_growth_7d', streams_daily_growth_7d from grown
    union all
    select snapshot_date, artist_key, 'consumption', 'streams_daily_growth_28d', streams_daily_growth_28d from grown
    union all
    select snapshot_date, artist_key, 'consumption', 'listeners_growth_7d', listeners_growth_7d from grown
    union all
    select snapshot_date, artist_key, 'consumption', 'listeners_growth_28d', listeners_growth_28d from grown
    union all
    select snapshot_date, artist_key, 'momentum', 'listener_momentum', listener_momentum from grown
    union all
    select snapshot_date, artist_key, 'intensity', 'streams_per_listener', streams_per_listener from grown
    union all
    select snapshot_date, artist_key, 'release_heat', 'song_share', song_share from grown
    union all
    select snapshot_date, artist_key, 'catalogue', 'catalogue_bench_share', catalogue_bench_share from grown
    union all
    select snapshot_date, artist_key, 'social_heat', 'youtube_daily_avg', cast(youtube_daily_avg as float64) from grown
    union all
    select
        snapshot_date,
        artist_key,
        'social_heat',
        'tiktok_creations',
        case
            when tiktok_creations is not null then cast(tiktok_creations as float64)
            when coalesce(tiktok_sound_rows, 0) > 0 then null
            when max(coalesce(tiktok_sound_rows, 0)) over (partition by snapshot_date) > 0 then 0
            else null
        end
    from grown
),
coverage as (
    select snapshot_date, metric, count(*) as n_artists, count(value) as n_present
    from metrics
    group by snapshot_date, metric
),
live_metrics as (
    select snapshot_date, metric
    from coverage
    where n_artists > 1 and n_present = n_artists
),
scored_metrics as (
    select
        metrics.snapshot_date,
        metrics.artist_key,
        metrics.component,
        metrics.metric,
        100.0 * percent_rank() over (
            partition by metrics.snapshot_date, metrics.metric
            order by metrics.value
        ) as metric_score
    from metrics
    inner join live_metrics as live
      on live.snapshot_date = metrics.snapshot_date
     and live.metric = metrics.metric
),
component_scores as (
    select snapshot_date, artist_key, component, avg(metric_score) as component_score
    from scored_metrics
    group by snapshot_date, artist_key, component
),
weighted as (
    select
        scores.snapshot_date,
        scores.artist_key,
        weights.scheme,
        scores.component,
        scores.component_score,
        weights.weight / sum(weights.weight) over (
            partition by scores.snapshot_date, scores.artist_key, weights.scheme
        ) as weight_used
    from component_scores as scores
    inner join {{ ref('index_weights') }} as weights
      on weights.component = scores.component
),
indexed as (
    select
        snapshot_date,
        artist_key,
        scheme,
        sum(weight_used * component_score) as engagement_index,
        max(case when component = 'consumption' then component_score end) as consumption_score,
        max(case when component = 'momentum' then component_score end) as momentum_score,
        max(case when component = 'intensity' then component_score end) as intensity_score,
        max(case when component = 'release_heat' then component_score end) as release_heat_score,
        max(case when component = 'catalogue' then component_score end) as catalogue_score,
        max(case when component = 'social_heat' then component_score end) as social_heat_score,
        array_to_string(
            [
                max(case when component = 'consumption' then 'consumption' end),
                max(case when component = 'momentum' then 'momentum' end),
                max(case when component = 'intensity' then 'intensity' end),
                max(case when component = 'release_heat' then 'release_heat' end),
                max(case when component = 'catalogue' then 'catalogue' end),
                max(case when component = 'social_heat' then 'social_heat' end)
            ],
            ', '
        ) as components_live,
        concat(cast(snapshot_date as string), '|', scheme, '|', artist_key) as index_key
    from weighted
    group by snapshot_date, artist_key, scheme
)
select
    grown.snapshot_date,
    grown.artist_key,
    grown.artist_name,
    grown.role,
    indexed.scheme,
    indexed.engagement_index,
    rank() over (
        partition by indexed.snapshot_date, indexed.scheme
        order by round(indexed.engagement_index, 10) desc
    ) as index_rank,
    indexed.consumption_score,
    indexed.momentum_score,
    indexed.intensity_score,
    indexed.release_heat_score,
    indexed.catalogue_score,
    indexed.social_heat_score,
    indexed.components_live,
    indexed.index_key,
    grown.streams_daily,
    grown.streams_total,
    grown.monthly_listeners,
    grown.listeners_daily_change,
    grown.listener_rank,
    grown.streams_per_listener,
    grown.release_heat,
    grown.catalogue_bench_share,
    grown.catalogue_share,
    grown.frontline_daily,
    grown.catalogue_daily,
    grown.frontline_tracks,
    grown.frontline_titles,
    grown.latest_release_title,
    grown.latest_release_date,
    grown.youtube_daily_avg,
    grown.youtube_views_total,
    grown.youtube_views_yesterday,
    grown.tiktok_creations
from indexed
join grown
  on grown.snapshot_date = indexed.snapshot_date
 and grown.artist_key = indexed.artist_key
