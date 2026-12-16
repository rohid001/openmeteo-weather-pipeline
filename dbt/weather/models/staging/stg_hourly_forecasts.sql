-- Ramalan per jam: 72 baris per lokasi per jam tarikan.
-- Array hourly.time dibongkar menjadi baris; nilai variabel lain diambil
-- dari array-nya masing-masing pada posisi yang sama.
with source as (

    select * from {{ source('raw', 'open_meteo_responses') }}

),

unnested as (

    select
        source.location_id,
        source.fetched_hour,
        source.ingested_at,
        source.loaded_at,
        source.payload -> 'hourly'              as hourly,
        hour_slot.forecast_time,
        (hour_slot.position - 1)::integer       as array_index -- ordinality mulai 1, indeks JSON mulai 0
    from source
    cross join lateral jsonb_array_elements_text(source.payload -> 'hourly' -> 'time')
        with ordinality as hour_slot (forecast_time, position)

)

select
    location_id,
    fetched_hour,
    ingested_at,
    loaded_at,
    forecast_time::timestamp as forecast_time_local,
    (
        extract(epoch from forecast_time::timestamp - (fetched_hour at time zone '{{ var("timezone") }}')) / 3600
    )::integer as lead_hours,
    (hourly -> 'temperature_2m' ->> array_index)::numeric               as temperature_2m,
    (hourly -> 'precipitation_probability' ->> array_index)::smallint   as precipitation_probability,
    (hourly -> 'precipitation' ->> array_index)::numeric                as precipitation,
    (hourly -> 'weather_code' ->> array_index)::smallint                as weather_code
from unnested