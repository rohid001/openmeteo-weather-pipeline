-- Snapshot hanya menyimpan jam yang belum lewat saat ramalan dikeluarkan (kontrak data bagian 4)
select location_id, forecast_time_local, issued_hour, lead_hours
from {{ ref('fact_hourly_forecast_snapshots') }}
where lead_hours < 0 or lead_hours > 71