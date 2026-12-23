{{ config(materialized='view') }}

select * from {{ source('raw', 'frontline_rules') }}
