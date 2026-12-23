{{ config(materialized='view') }}

select * from {{ source('raw', 'spotify_listener_snapshots') }}
