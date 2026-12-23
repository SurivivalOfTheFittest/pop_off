{{ config(materialized='view') }}

select * from {{ source('raw', 'youtube_artist_totals') }}
