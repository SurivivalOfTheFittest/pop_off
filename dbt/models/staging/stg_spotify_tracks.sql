{{ config(materialized='view') }}

select * from {{ source('raw', 'spotify_track_snapshots') }}
