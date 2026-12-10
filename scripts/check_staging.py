"""Cek hasil staging dbt terhadap tabel raw.

Tiga pemeriksaan:
1. jumlah baris per model dan per jam tarikan (5 / 360 / 15),
2. rentang lead_hours per jam tarikan,
3. setiap nilai hourly di staging sama dengan nilai di array payload raw
    pada posisi yang sama (dihitung di Python, bukan di SQL).
    
Jalankan dari root project setelah 'python -m ingestion.run_dbt build':
    python -m scripts.check_staging
"""

from decimal import Decimal

from ingestion import config
from ingestion.warehouse import connect

EXPECTED_PER_HOUR = {
    "stg_current_weather": 5,
    "stg_hourly_forecasts": 360,
    "stg_daily_forecasts": 15,
}
HOURLY_COLUMNS = ["temperature_2m", "precipitation_probability", "precipitation", "weather_code"]

def row_counts(conn):
    """Kembalikan list (model, jumlah baris, jumlah jam tarikan)."""
    counts = []
    for model in EXPECTED_PER_HOUR:
        rows, hours = conn.execute(
            f"select count(*), count(distinct fetched_hour) from staging.{model}"
        ).fetchone()
        counts.append((model, rows, hours))
    return counts

def lead_ranges(conn):
    """Rentang lead_hours per jam tarikan, jam ditampilkan dalam WIB."""
    return conn.execute(
        """
        select to_char(fetched_hour at time zone %(tz)s, 'YYYY-MM-DD HH24:MI') as fetched_hour_wib,
            min(lead_hours), max(lead_hours),
            count(*) filter (where lead_hours >= 0) as future_rows
        from staging.stg_hourly_forecasts
        group by fetched_hour
        order by fetched_hour
        """,
        {"tz": config.TIMEZONE}
    ).fetchall()
    
def as_float(value):
    """Samakan tipe angka: numeric dari Postgres (Decimal) dan angka JSON."""
    if isinstance(value, Decimal):
        return float(value)
    return value

def compare_hourly_with_raw(conn):
    """Bandingkan staging hourly dengan array payload untuk jam tarikan terbaru."""
    latest = conn.execute("select max(fetched_hour) from raw.open_meteo_responses").fetchone()[0]
    payloads = dict(
        conn.execute(
            "select location_id, payload -> 'hourly' from raw.open_meteo_responses where fetched_hour = %s",
            [latest],
        ).fetchall()
    )
    staged = conn.execute(
        f"""
        select location_id, forecast_time_local, {', '.join(HOURLY_COLUMNS)}
        from staging.stg_hourly_forecasts
        where fetched_hour = %s
        order by location_id, forecast_time_local
        """,
        [latest],
    ).fetchall()
    
    mismatches = []
    position = {} # posisi baris berikutnya per lokasi
    for location_id, forecast_time, *values in staged:
        index = position.get(location_id, 0)
        position[location_id] = index + 1
        hourly = payloads[location_id]
        if forecast_time.strftime("%Y-%m-%dT%H:%M") != hourly["time"][index]:
            mismatches.append((location_id, index, "time"))
        for column, value in zip(HOURLY_COLUMNS, values):
            if as_float(value) != hourly[column][index]:
                mismatches.append((location_id, index, column))
    return latest, len(staged), mismatches

if __name__ == "__main__":
    with connect() as conn:
        print(f"{'model':<22} {'rows':>6} {'fetch_hours':>12} {'per_hour':>9}")
        for model, rows, hours in row_counts(conn):
            per_hour = rows // hours if hours else 0
            flag = "OK" if per_hour == EXPECTED_PER_HOUR[model] else f"expected {EXPECTED_PER_HOUR[model]}"
            print(f"{model:<22} {rows:>6} {hours:>12} {per_hour:>9} {flag}")
        
        print()
        print(f"{'fetched_hour (WIB)':<20} {'lead_min':>8} {'lead_max':>8} {'future_rows':>12}")
        for fetched_hour, lead_min, lead_max, future_rows in lead_ranges(conn):
            print(f"{fetched_hour:<20} {lead_min:>8} {lead_max:>8} {future_rows:>12}")
        
        print()
        latest, checked, mismatches = compare_hourly_with_raw(conn)
        values = checked * (len(HOURLY_COLUMNS) + 1)
        print(f"position check (latest fetch hour): {checked} rows, {values} values, mismatches={len(mismatches)}")
        for mismatch in mismatches[:5]:
            print(f"    mismatch: location_id={mismatch[0]} index={mismatch[1]} column={mismatch[2]}")
        if mismatches:
            raise SystemExit(1)