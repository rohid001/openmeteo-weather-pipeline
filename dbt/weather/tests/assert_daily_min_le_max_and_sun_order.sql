-- Ramalan harian harus masuk akal (kontrak data bagian 7):
-- suhu minimum tidak melibihi maksimum, dan matahari terbit sebelum terbenam pada tanggal yang sama.
select
    location_id,
    fetched_hour,
    forecast_date,
    temperature_2m_min,
    temperature_2m_max,
    sunrise_local,
    sunset_local
from {{ ref('stg_daily_forecasts') }}
where temperature_2m_min > temperature_2m_max
    or sunrise_local >= sunset_local
    or sunrise_local::date <> forecast_date