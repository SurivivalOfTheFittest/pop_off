{{ config(materialized='view') }}

select * from {{ source('raw', 'youtube_video_snapshots') }}
