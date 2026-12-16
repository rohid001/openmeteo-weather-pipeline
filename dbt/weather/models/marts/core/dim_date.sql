-- Dimensi tanggal: 1 baris per hari dari var date_start sampai date_end (dbt_project.yml)
with days as (
    
    select generate_series(
        '{{ var("date_start") }}'::date,
        '{{ var("date_end") }}'::date,
        interval '1 day'
    ):: date as date_day

)

select
    date_day,
    extract(year from date_day)::smallint               as year,
    extract(month from date_day)::smallint              as month,
    to_char(date_day, 'FMMonth')                        as month_name_en,
    extract(day from date_day)::smallint                as day_of_month,
    extract(isodow from date_day)::smallint             as day_of_week, -- 1 = Senin, 7 = Minggu
    to_char(date_day, 'FMday')                          as day_name_en,
    (array['Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu', 'Minggu'])[extract(isodow from date_day)::integer]            as day_name_id,
    extract(isodow from date_day) in (6, 7)             as is_weekend
from days