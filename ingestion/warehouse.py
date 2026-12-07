"""Koneksi ke warehouse PostgreSQL dari environment variable.

lokal: nilai dari .env (dibaca saat ingestion.config di-import).
Cloud (Fase 7b): nilai dari GitHub Secrets, dengan WAREHOUSE_SSLMODE=require.
"""

import os

import psycopg

from ingestion import config # noqa: F401 (import ini memastikan .env sudah dibaca)

def require_env(name):
    """Ambil environment variable; gagal dengan pesan jelas bila kosong."""
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"environment variable {name} is not set")
    return value

def get_conninfo():
    return psycopg.conninfo.make_conninfo(
        host=require_env("WAREHOUSE_HOST"),
        port=require_env("WAREHOUSE_PORT"),
        dbname=require_env("WAREHOUSE_DB"),
        user=require_env("WAREHOUSE_USER"),
        password=require_env("WAREHOUSE_PASSWORD"),
        sslmode=os.getenv("WAREHOUSE_SSLMODE") or "prefer",
        connect_timeout=10,
    )
    
def connect():
    """Koneksi baru (autocommit mati: perubahan disimpan saat blok 'with' selesai tanpa 
    error)."""
    return psycopg.connect(get_conninfo())