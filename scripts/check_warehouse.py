"""Cek koneksi ke warehouse PostgreSQL (container) memakai kredensial di .env."""

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def require_env(name):
    """Ambil environment variable, berhenti dengan pesan jelas bila kosong."""
    value = os.getenv(name)
    if not value:
        raise SystemExit(f"Environment variable {name} belum diisi di .env")
    return value

def get_conninfo():
    return psycopg.conninfo.make_conninfo(
        host=require_env("WAREHOUSE_HOST"),
        port=require_env("WAREHOUSE_PORT"),
        dbname=require_env("WAREHOUSE_DB"),
        user=require_env("WAREHOUSE_USER"),
        password=require_env("WAREHOUSE_PASSWORD"),
        connect_timeout=5,
    )
    
if __name__=="__main__":
    load_dotenv(PROJECT_ROOT / ".env")
    with psycopg.connect(get_conninfo()) as conn:
        version = conn.execute("SHOW server_version").fetchone()[0]
        database, user = conn.execute("SELECT current_database(), current_user").fetchone()
        tz = conn.execute("SHOW timezone").fetchone()[0]
    print(f"Connected   : {user}@{database}")
    print(f"Server      : PostgreSQL {version}")
    print(f"Time zone   : {tz}")