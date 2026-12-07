"""Load: muat file bronze ke tabel raw.open_meteo_responses
(1 baris per lokasi x jam tarikan, upsert: ingested_at terbaru menang).

Jalankan dari root project:
    python -m ingestion.load_raw            # file bronze terbaru
    python -m ingestion.load_raw --replay   # semua file bronze, urut nama
    python -m ingestion.load_raw PATH       # satu file tertentu
"""

import argparse
import gzip
import json
import logging
from datetime import datetime
from pathlib import Path

from psycopg import sql
from psycopg.types.json import Jsonb

from ingestion import config
from ingestion.warehouse import connect

logger = logging.getLogger(__name__)

RAW_SCHEMA = "raw"
RAW_TABLE = "open_meteo_responses"

# ---------- Tahap A: tabel raw ----------

CREATE_SQL = """
create schema if not exists {schema};
create table if not exists {schema}.{table} (
    location_id     smallint            not null,
    fetched_hour    timestamptz         not null,
    ingested_at     timestamptz         not null,
    run_id          text                not null,
    grid_latitude   double precision    not null,
    grid_longitude  double precision    not null,
    payload         jsonb               not null,
    source_file     text                not null,
    loaded_at       timestamptz         not null default now(),
    primary key (location_id, fetched_hour)
)
"""

def table_name(schema=RAW_SCHEMA):
    """Nama tabel lengkap yang aman dipakai di SQL (schema bisa diganti oleh test)."""
    return sql.SQL("{}.{}").format(sql.Identifier(schema), sql.Identifier(RAW_TABLE))

def ensure_table(conn, schema=RAW_SCHEMA):
    """Buat schema dan table raw bila belum ada; aman dijalankan berulang kali."""
    conn.execute(sql.SQL(CREATE_SQL).format(schema=sql.Identifier(schema), table=sql.Identifier(RAW_TABLE)))
    
def count_rows(conn, schema=RAW_SCHEMA):
    """Jumlah baris dan jumlah jam tarikan yang berbeda."""
    query = sql.SQL("select count(*), count(distinct fetched_hour) from {}").format(table_name(schema))
    return conn.execute(query).fetchone()

# ---------- Tahap B: dari envelope ke baris, lalu upsert ----------

UPSERT_SQL = """
insert into {table} as t
    (location_id, fetched_hour, ingested_at, run_id, grid_latitude, grid_longitude, payload, source_file)
values
    (%(location_id)s, %(fetched_hour)s, %(ingested_at)s, %(run_id)s,
    %(grid_latitude)s, %(grid_longitude)s, %(payload)s, %(source_file)s)
on conflict (location_id, fetched_hour) do update set
    ingested_at = excluded.ingested_at,
    run_id = excluded.run_id,
    grid_latitude = excluded.grid_latitude,
    grid_longitude = excluded.grid_longitude,
    payload = excluded.payload,
    source_file = excluded.source_file,
    loaded_at = now()
where excluded.ingested_at > t.ingested_at
returning (xmax= 0) as inserted
"""

def read_envelope(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)
    
def rows_from_envelope(envelope, source_file):
    """Pecah satu envelope menjadi 1 baris per lokasi."""
    location_ids, response = envelope["location_ids"], envelope["response"]
    if len(location_ids) != len(response):
        raise ValueError(f"{source_file}: {len(location_ids)} location_ids but {len(response)} response items")
    ingested_at = datetime.fromisoformat(envelope["ingested_at"])
    fetched_hour = ingested_at.replace(minute=0, second=0, microsecond=0)
    return [
        {
            "location_id": location_id,
            "fetched_hour": fetched_hour,
            "ingested_at": ingested_at,
            "run_id": envelope["run_id"],
            "grid_latitude": item["latitude"],
            "grid_longitude": item["longitude"],
            "payload": Jsonb(item),
            "source_file": source_file,
        }
        for location_id, item in zip(location_ids, response)
    ]

def upsert_rows(conn, rows, schema=RAW_SCHEMA):
    """Upsert per baris; kembalikan jumlah inserted, update, unchanged."""
    query = sql.SQL(UPSERT_SQL).format(table=table_name(schema))
    inserted = updated = 0
    with conn.cursor() as cur:
        for row in rows:
            cur.execute(query, row)
            result = cur.fetchone()
            if result is None:
                continue # baris lama lebih baru atau sama -> tidak disentuh
            if result[0]:
                inserted += 1
            else:
                updated += 1
    return {"inserted": inserted, "updated": updated, "unchanged": len(rows) - inserted - updated}

def source_name(path, bronze_dir):
    """Path relatif terhadap folder bronze(dengan '/'), atau nama file bila di luar folder itu."""
    try:
        return Path(path).resolve().relative_to(Path(bronze_dir).resolve()).as_posix()
    except ValueError:
        return Path(path).name
    
def load_file(conn, path, bronze_dir=config.BRONZE_DIR, schema=RAW_SCHEMA):
    """Muat satu file bronze dalam satu transaksi: semua 5 baris masuk, atau tidak sama sekali."""
    source_file = source_name(path, bronze_dir)
    rows = rows_from_envelope(read_envelope(path), source_file)
    with conn.transaction():
        stats = upsert_rows(conn, rows, schema)
    logger.info(
        "loaded %s: rows=%d inserted=%d updated=%d unchanged=%d",
        source_file, len(rows), stats["inserted"], stats["updated"], stats["unchanged"],
    )
    return stats

# ---------- Tahap C: CLI, mode replay ----------

def bronze_files(bronze_dir=config.BRONZE_DIR):
    """Semua file bronze, urut nama (= urut waktu karena nama memuat timestamp UTC)."""
    return sorted(bronze_dir.glob("ingest_date=*/run_*.json.gz"))

def run_load(paths, bronze_dir=config.BRONZE_DIR, schema=RAW_SCHEMA):
    """Muat beberapa file; kembalikan total inserted/updated/unchanged."""
    totals = {"inserted": 0, "updated": 0, "unchanged": 0}
    with connect() as conn:
        ensure_table(conn, schema)
        for path in paths:
            stats = load_file(conn, path, bronze_dir, schema)
            for key in totals:
                totals[key] += stats[key]
        n_rows, n_hours = count_rows(conn, schema)
    logger.info(
        "%s.%s: %d rows, %d fetch hour(s) | this run: files=%d inserted=%d updated=%d unchanged=%d",
        schema, RAW_TABLE, n_rows, n_hours, len(paths), totals["inserted"], totals["updated"], totals["unchanged"],
    )
    return totals

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Load bronze files into raw.open_meteo_responses")
    parser.add_argument("path", nargs="?", type=Path, help="one bronze file (default:latest)")
    parser.add_argument("--replay", action="store_true", help="load every bronze file")
    args = parser.parse_args()
    
    files = bronze_files()
    if args.replay:
        selected = files
    elif args.path:
        selected = [args.path]
    else:
        selected = files[-1:]
    if not selected:
        raise SystemExit("no bronze files found; run python -m ingestion.extract first")
    run_load(selected)
