-- Ramalan per jam terbaru: 1 baris per lokasi per jam ramalan.
-- Dari semua jam tarikan yang meramalkan jam itu, yang terbaru menang.
{{

    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key=['location_id', 'forecast_time_local']
    )

}}

with candidates as (

    select *
    from {{ ref('stg_hourly_forecasts') }}
    {% if is_incremental() %}
    -- Hanya kunci yang tersentuh baris raw baru sejak build terakhir,
    -- tetapi semua jam tarikan untuk kunci itu ikut dibandingkan
    where (location_id, forecast_time_local) in (
        select location_id, forecast_time_local
        from {{ ref('stg_hourly_forecasts') }}
        where loaded_at > (select coalesce(max(source_loaded_at), '-infinity') from {{ this }})
    )
    {% endif %}

),

ranked as (

    select
        *,
        row_number() over (
            partition by location_id, forecast_time_local
            order by fetched_hour desc
        ) as issue_rank,
        max(loaded_at) over (partition by location_id, forecast_time_local) as source_loaded_at
        from candidates

)

select
    location_id,
    forecast_time_local,
    forecast_time_local::date as forecast_date,
    fetched_hour                as issued_hour,
    lead_hours,
    temperature_2m,
    precipitation_probability,
    precipitation,
    weather_code,
    ingested_at,
    source_loaded_at
from ranked
where issue_rank = 1