{{ config(severity='warn') }}

-- Setiap jam dalam 24 jam terakhir (yang sudah selesai) harus punya jam tarikan di raw.
-- Baris yang muncul = jam yang terlewat. Severity warn: build tetap jalan, tetapi
-- celah terlihat di output. Akan lulus setelah pipeline berjalan tiap jam (Fase 7).
with expected_hours as (

    select generate_series(
        date_trunc('hour', now()) - interval '24 hours',
        date_trunc('hour', now()) - interval '1 hour',
        interval '1 hour'
    ) as expected_hour

),

fetched_hours as (
    select distinct fetched_hour
    from {{ source('raw', 'open_meteo_responses') }}
)

select expected_hour as missing_fetch_hour
from expected_hours
left join fetched_hours on fetched_hours.fetched_hour = expected_hours.expected_hour
where fetched_hours.fetched_hour is null