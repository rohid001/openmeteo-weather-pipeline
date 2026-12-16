-- Ramalan harian: 3 baris per lokasi per jam tarikan (hari ini, besok, lusa)
with source as (

    select * from {{ source('raw', 'open_meteo_responses') }}

),

unnested as (

    select
        source.location_id,
        source.fetched_hour,
        source.ingested_at,
        source.loaded_at,
        source.payload -> 'daily'               as daily,
        day_slot.forecast_date,
        (day_slot.position - 1)::integer        as array_index  -- ordinality mulai 1, indeks JSON mulai 0
    from source
    cross join lateral jsonb_array_elements_text(source.payload -> 'daily' -> 'time')
        with ordinality as day_slot (forecast_date, position)

)

select
    location_id,
    fetched_hour,
    ingested_at,
    loaded_at,
    forecast_date::date as forecast_date,
    (daily -> 'temperature_2m_max' ->> array_index)::numeric        as temperature_2m_max,
    (daily -> 'temperature_2m_min' ->> array_index)::numeric        as temperature_2m_min,
    (daily -> 'precipitation_sum' ->> array_index)::numeric         as precipitation_sum,
    (daily -> 'sunrise' ->> array_index)::timestamp                 as sunrise_local,
    (daily -> 'sunset' ->> array_index)::timestamp                  as sunset_local
from unnested