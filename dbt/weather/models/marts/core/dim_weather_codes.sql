-- Dimensi kode cuaca WMO: label Inggris/Indonesia dan kategori
select
    weather_code,
    description_en,
    description_id,
    category
from {{ ref('wmo_weather_codes') }}