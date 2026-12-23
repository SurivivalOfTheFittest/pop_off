{{ config(materialized='view') }}

select * from {{ source('raw', 'artist_dim') }}
