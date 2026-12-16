-- Tabel "latest" harus memakai jam tarikan terbaru yang meramalkan kunci itu.
-- Baris yang muncul = ramalan lama yang menimpa ramalan baru (atau sebaliknya tertinggal).
with newest_hourly as (

    select location_id, forecast_time_local, max(fetched_hour) as newest_issue
    from {{ ref('stg_hourly_forecasts') }}
    group by location_id, forecast_time_local

),

newest_daily as (

    select location_id, forecast_date, max(fetched_hour) as newest_issue
    from {{ ref('stg_daily_forecasts') }}
    group by location_id, forecast_date

)

select 'fact_hourly_forecasts' as model_name, f.location_id, f.issued_hour, n.newest_issue
from {{ ref('fact_hourly_forecasts') }} as f
join newest_hourly as n using (location_id, forecast_time_local)
where f.issued_hour <> n.newest_issue

union all

select 'fact_daily_forecasts', f.location_id, f.issued_hour, n.newest_issue
from {{ ref('fact_daily_forecasts') }} as f
join newest_daily as n using (location_id, forecast_date)
where f.issued_hour <> n.newest_issue