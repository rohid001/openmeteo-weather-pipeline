-- Ramalan harian terbaru: 1 baris per lokasi per tanggal.
-- Dari semua jam terikan yang maramalkan tanggal itu, yang terbaru menang.
{{

    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key=['location_id', 'forecast_date']
    )

}}

with candidates as (

    select *
    from {{ ref('stg_daily_forecasts') }}
    {% if is_incremental() %}
    -- Hanya kunci yang tersentuh baris raw baru sejak build terakhir,
    -- tatapi semua jam tarikan untuk kunci itu ikut dibandingkan
    where (location_id, forecast_date) in (
        select location_id, forecast_date
        from {{ ref('stg_daily_forecasts') }}
        where loaded_at > (select coalesce(max(source_loaded_at), '-infinity') from {{ this }})
    )
    {% endif %}

),

ranked as (

    select
        *,
        row_number() over (
            partition by location_id, forecast_date
            order by fetched_hour desc
        ) as issue_rank,
        max(loaded_at) over (partition by location_id, forecast_date) as source_loaded_at
    from candidates

)

select 
    location_id,
    forecast_date,
    fetched_hour as issued_hour,
    temperature_2m_min,
    temperature_2m_max,
    precipitation_sum,
    sunrise_local,
    sunset_local,
    ingested_at,
    source_loaded_at
from ranked
where issue_rank = 1
