-- Setiap jam tarikan harus punya 5 baris current, 360 hourly, dan 15 daily
-- (kontrak data bagian 7). Baris yang muncul di sini = jam tarikan yang salah hitung.
with row_counts as (

    select 'stg_current_weather' as model_name, fetched_hour, count(*) as row_count, 5 as expected_rows
    from {{ ref('stg_current_weather') }}
    group by fetched_hour

    union all

    select 'stg_hourly_forecasts', fetched_hour, count(*), 360
    from {{ ref('stg_hourly_forecasts') }}
    group by fetched_hour

    union all

    select 'stg_daily_forecasts', fetched_hour, count(*), 15
    from {{ ref('stg_daily_forecasts') }}
    group by fetched_hour

)

select *
from row_counts
where row_count <> expected_rows