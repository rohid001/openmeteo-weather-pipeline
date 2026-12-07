"""Test ingestion.load_raw.

Test unit berjalan tanpa database. Test integrasi memakai warehouse dari .env
di schema sementara (test_raw_xxxxxx) yang dihapus lagi setelah test;
bila warehouse tidak bisa dihubungi, test integrasi di-skip.
"""

import copy
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

from ingestion import extract, load_raw, warehouse

FIXTURE_FILE = Path(__file__).resolve().parent / "fixtures" / "open_meteo_forecast.json"
T_10_05 = datetime(2026, 12, 4, 3, 5, 0, tzinfo=timezone.utc)   # 10:05 WIB
T_10_40 = datetime(2026, 12, 4, 3, 40, 0, tzinfo=timezone.utc)  # 10:40 WIB, jam terikan sama
T_11_05 = datetime(2026, 12, 4, 4, 5, 0, tzinfo=timezone.utc)   # 11:05 WIB, jam tarikan berikutnya

@pytest.fixture
def sample():
    return json.loads(FIXTURE_FILE.read_text(encoding="utf-8"))

def write_run(bronze_dir, sample, ingested_at, temp_shift=0.0):
    """Buat satu file bronze; temp_shift mengubah suhu current supaya isi tiap run bisa dibedakan."""
    data = copy.deepcopy(sample)
    for item in data:
        item["current"]["temperature_2m"] = round(item["current"]["temperature_2m"] + temp_shift, 1)
    envelope = extract.make_envelope(data, [1, 2, 3, 4, 5], "http://test", {}, ingested_at)
    return extract.write_bronze(envelope, extract.bronze_path(ingested_at, bronze_dir))

@pytest.fixture
def db():
    """Koneksi ke warehouse + nama schema sementara; dibersihkan setelah test."""
    try:
        conn = psycopg.connect(warehouse.get_conninfo())
    except (RuntimeError, psycopg.OperationalError) as exc:
        pytest.skip(f"warehouse not reachable: {exc}")
    schema = f"test_raw_{uuid.uuid4().hex[:8]}"
    yield conn, schema
    conn.rollback()
    for name in (schema, f"{schema}_b"):
        conn.execute(sql.SQL("drop schema if exists {} cascade").format(sql.Identifier(name)))
    conn.commit()
    conn.close()

def fetch_all(conn, schema):
    query = sql.SQL(
        "select location_id, fetched_hour, ingested_at, run_id, payload, source_file "
        "from {} order by fetched_hour, location_id"
    ).format(load_raw.table_name(schema))
    return conn.execute(query).fetchall()

def current_temps(conn, schema):
    query = sql.SQL(
        "select (payload->'current'->>'temperature_2m')::numeric from {} order by location_id"
    ).format(load_raw.table_name(schema))
    return [float(row[0]) for row in conn.execute(query).fetchall()]

# ---------- unit test (tanpa database) ----------

def test_rows_from_envelope(sample):
    envelope = extract.make_envelope(sample, [1, 2, 3, 4, 5], "http://test", {}, T_10_40)
    rows = load_raw.rows_from_envelope(envelope, "f.json.gz")
    assert [row["location_id"] for row in rows] == [1, 2, 3, 4, 5]
    assert rows[0]["fetched_hour"] == datetime(2026, 12, 4, 3, 0, tzinfo=timezone.utc)
    assert rows[0]["ingested_at"] == T_10_40
    assert rows[1]["grid_latitude"] == sample[1]["latitude"]
    assert rows[4]["payload"].obj is envelope["response"][4]

def test_rows_reject_mismatched_envelope(sample):
    envelope = extract.make_envelope(sample, [1, 2, 3, 4], "http://test", {}, T_10_40)
    with pytest.raises(ValueError, match="4 location_ids but 5 response items"):
        load_raw.rows_from_envelope(envelope, "f.json.gz")
        
def test_bronze_files_sorted_by_time(tmp_path, sample):
    for ts in (T_11_05, T_10_05, T_10_40):
        write_run(tmp_path, sample, ts)
    names = [path.name for path in load_raw.bronze_files(tmp_path)]
    assert names == ["run_20261204T030500Z.json.gz", "run_20261204T034000Z.json.gz", "run_20261204T040500Z.json.gz"]
    
# ---------- integration test (butuh warehouse) ----------

def test_first_load_inserts_one_row_per_location(db, tmp_path, sample):
    conn, schema = db
    load_raw.ensure_table(conn, schema)
    stats = load_raw.load_file(conn, write_run(tmp_path, sample, T_10_05), tmp_path, schema)
    assert stats == {"inserted": 5, "updated": 0, "unchanged": 0}
    assert load_raw.count_rows(conn, schema) == (5, 1)
    
def test_reloading_same_file_changes_nothing(db, tmp_path, sample):
    conn, schema = db
    load_raw.ensure_table(conn, schema)
    path = write_run(tmp_path, sample, T_10_05)
    load_raw.load_file(conn, path, tmp_path, schema)
    before = fetch_all(conn, schema)
    stats = load_raw.load_file(conn, path, tmp_path, schema)
    assert stats == {"inserted": 0, "updated": 0, "unchanged": 5}
    assert fetch_all(conn, schema) == before
    
def test_newer_run_in_same_hour_replaces(db, tmp_path, sample):
    conn, schema = db
    load_raw.ensure_table(conn, schema)
    load_raw.load_file(conn, write_run(tmp_path, sample, T_10_05), tmp_path, schema)
    stats = load_raw.load_file(conn, write_run(tmp_path, sample, T_10_40, temp_shift=1.0), tmp_path, schema)
    assert stats == {"inserted": 0, "updated": 5, "unchanged": 0}
    assert load_raw.count_rows(conn, schema) == (5, 1)
    expected = [round(item["current"]["temperature_2m"] + 1.0, 1) for item in sample]
    assert current_temps(conn, schema) == expected
    
def test_older_run_never_overwrites_newer(db, tmp_path, sample):
    conn, schema = db
    load_raw.ensure_table(conn, schema)
    newer = write_run(tmp_path, sample, T_10_40, temp_shift=1.0)
    older = write_run(tmp_path, sample, T_10_05)
    load_raw.load_file(conn, newer, tmp_path, schema)
    stats = load_raw.load_file(conn, older, tmp_path, schema)
    assert stats == {"inserted": 0, "updated": 0, "unchanged": 5}
    expected = [round(item["current"]["temperature_2m"] + 1.0, 1) for item in sample]
    assert current_temps(conn, schema) == expected
    
def test_next_hour_is_a_new_snapshot(db, tmp_path, sample):
    conn, schema = db
    load_raw.ensure_table(conn, schema)
    load_raw.load_file(conn, write_run(tmp_path, sample, T_10_05), tmp_path, schema)
    stats = load_raw.load_file(conn, write_run(tmp_path, sample, T_11_05), tmp_path, schema)
    assert stats == {"inserted": 5, "updated": 0, "unchanged":0}
    assert load_raw.count_rows(conn, schema) == (10, 2)
    
def test_replay_order_does_not_matter(db, tmp_path, sample):
    conn, schema = db
    schema_b = f"{schema}_b"
    files = [
        write_run(tmp_path, sample, T_10_05),
        write_run(tmp_path, sample, T_10_40, temp_shift=1.0),
        write_run(tmp_path, sample, T_11_05, temp_shift=2.0),
    ]
    load_raw.ensure_table(conn, schema)
    load_raw.ensure_table(conn, schema_b)
    for path in files:
        load_raw.load_file(conn, path, tmp_path, schema)
    for path in reversed(files):
        load_raw.load_file(conn, path, tmp_path, schema_b)
    assert fetch_all(conn, schema) == fetch_all(conn, schema_b)
    assert load_raw.count_rows(conn, schema) == (10, 2)
    
def test_run_load_commits_and_counts(db, tmp_path, sample):
    conn, schema = db
    files = [write_run(tmp_path, sample, T_10_05), write_run(tmp_path, sample, T_11_05)]
    totals = load_raw.run_load(files, bronze_dir=tmp_path, schema=schema)
    assert totals == {"inserted": 10, "updated": 0, "unchanged": 0}
    # run_load memakai koneksinya sendiri; data harus sudah ter-commit dan terlihat dari koneksi test
    assert load_raw.count_rows(conn, schema) == (10, 2)