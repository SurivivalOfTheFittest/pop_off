{{ config(materialized='view') }}

select * from {{ source('raw', 'tiktok_sound_snapshots') }}
