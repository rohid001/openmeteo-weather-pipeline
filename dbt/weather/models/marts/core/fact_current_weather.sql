-- Cuaca saat ini: 1 baris per lokasi per waktu observasi.
-- Kalau waktu observasi yang sama muncul di dua jam tarikan, jam tarikan terbaru menang.
{{

    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key=['location_id', 'observed_at_local']
    )

}}

with candidates as (

    select *
    from {{ ref('stg_current_weather') }}
    {% if is_incremental() %}
    -- Hanya kunci yang tersentuh baris raw baru sejak build terakhir,
    -- tetapi semua jam tarikan untuk kunci itu ikut dibandingkan
    where (location_id, observed_at_local) in (
        select location_id, observed_at_local
        from {{ ref('stg_current_weather') }}
        where loaded_at > (select coalesce(max(source_loaded_at), '-infinity') from {{ this }})
    )
    {% endif %}

),

ranked as (

    select
        *,
        row_number() over (
            partition by location_id, observed_at_local
            order by fetched_hour desc
        ) as issue_rank,
        max(loaded_at) over (partition by location_id, observed_at_local) as source_loaded_at
    from candidates

)

select
    location_id,
    observed_at_local,
    observed_at_local::date as observed_date,
    fetched_hour,
    temperature_2m,
    apparent_temperature,
    relative_humidity_2m,
    precipitation,
    weather_code,
    wind_speed_10m,
    ingested_at,
    source_loaded_at
from ranked
where issue_rank = 1