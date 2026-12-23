{{ config(materialized='view') }}

select * from {{ source('raw', 'spotify_artist_totals') }}
