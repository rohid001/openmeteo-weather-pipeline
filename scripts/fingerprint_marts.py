"""Sidik jari (fingerprint) tabel marts: jumlah baris dan hash MD5 seluruh isinya.

Dipakai untuk membuktinya bahwa build incremental menghasilkan isi yang sama
persis dengan full refresh (kontrak data bagian 6).

Jalankan dari root project:
    python -m scripts.fingerprint_marts                # tampilkan saja
    python -m scripts.fingerprint_marts --save data/fp_incremental.json
    python -m scripts.fingerprint_marts --compare data/fp_incremental.json
"""

import argparse
import json
from pathlib import Path

from psycopg import sql

from ingestion.warehouse import connect

# Tabel dan kolom kunci untuk mengurutkan baris sebelum di-hash
MART_TABLES = {
    "dim_locations": ["location_id"],
    "dim_weather_codes": ["weather_code"],
    "dim_date": ["date_day"],
    "fact_current_weather": ["location_id", "observed_at_local"],
    "fact_hourly_forecast_snapshots": ["location_id", "forecast_time_local", "issued_hour"],
    "fact_hourly_forecasts": ["location_id", "forecast_time_local"],
    "fact_daily_forecasts": ["location_id", "forecast_date"],
}

def fingerprint(conn, table, key_columns):
    """Kembalikan (jumlah baris, md5) untuk satu tabel di schema marts."""
    query = sql.SQL(
        "select count(*), md5(coalesce(string_agg(t::text, '|' order by {keys}), '')) "
        "from marts.{table} as t"
    ).format(
        keys=sql.SQL(", ").join(sql.Identifier("t", column) for column in key_columns),
        table=sql.Identifier(table),
    )
    rows, digest = conn.execute(query).fetchone()
    return {"rows": rows, "md5": digest}

def fingerprint_all(conn):
    return {table: fingerprint(conn, table, keys) for table, keys in MART_TABLES.items()}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fingerprint marts tables")
    parser.add_argument("--save", type=Path, help="simpan hasil ke file JSON")
    parser.add_argument("--compare", type=Path, help="bandingkan dengan file JSON sebelumnya")
    args = parser.parse_args()
    
    with connect() as conn:
        current = fingerprint_all(conn)
    
    previous = json.loads(args.compare.read_text()) if args.compare else {}
    print(f"{'table':<32} {'rows':>7}   {'md5':<32} {'compare' if previous else ''}")
    differences = 0
    for table, result in current.items():
        status = ""
        if previous:
            same = previous.get(table) == result
            status = "same" if same else "DIFFERENT"
            differences += 0 if same else 1
        print(f"{table:<32} {result['rows']:>7} {result['md5']} {status}")
    
    if args.save:
        args.save.parent.mkdir(parents=True, exist_ok=True)
        args.save.write_text(json.dumps(current, indent=2) + "\n")
        print(f"saved: {args.save}")
    if previous:
        print(f"different: {differences}")
        if differences:
            raise SystemExit(1)