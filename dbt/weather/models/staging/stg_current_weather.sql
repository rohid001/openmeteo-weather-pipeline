-- Cuaca saat ini: 1 baris per lokasi per jam tarikan (objek "current" di payload)
with source as(

    select * from {{ source('raw', 'open_meteo_responses') }}

)

select
    location_id,
    fetched_hour,
    ingested_at,
    loaded_at,
    run_id,
    (payload -> 'current' ->> 'time')::timestamp                as observed_at_local,
    (payload -> 'current' ->> 'interval')::integer              as interval_seconds,
    (payload -> 'current' ->> 'temperature_2m')::numeric        as temperature_2m,
    (payload -> 'current' ->> 'relative_humidity_2m')::smallint as relative_humidity_2m,
    (payload -> 'current' ->> 'apparent_temperature')::numeric  as apparent_temperature,
    (payload -> 'current' ->> 'precipitation')::numeric         as precipitation,
    (payload -> 'current' ->> 'weather_code')::smallint         as weather_code,
    (payload -> 'current' ->> 'wind_speed_10m')::numeric        as wind_speed_10m
from source