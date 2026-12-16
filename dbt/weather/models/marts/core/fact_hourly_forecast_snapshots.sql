-- Riwayat ramalan per jam: setiap jam tarikan menyimpan ramalannya sendiri
-- untuk jam yang belum lewar (lead_hours >= 0). Dipakai untuk mengukur akurasi.
{{

    config(
        materialized='incremental',
        incremental_strategy='merge',
        unique_key=['location_id', 'forecast_time_local', 'issued_hour']
    )

}}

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
    loaded_at                   as source_loaded_at
from {{ ref('stg_hourly_forecasts') }}
where lead_hours >= 0
{% if is_incremental() %}
    -- Baris raw yang baru dimuat atau diperbarui sejak build terakhir
    and loaded_at > (select coalesce(max(source_loaded_at), '-infinity') from {{ this }})
{% endif %}