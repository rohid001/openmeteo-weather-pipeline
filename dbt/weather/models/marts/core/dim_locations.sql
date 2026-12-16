-- Dimensi lokasi: 1 baris per kota, langsung dari seed config/locations.csv
select
    location_id,
    city,
    province,
    latitude,
    longitude
from {{ ref('locations') }}