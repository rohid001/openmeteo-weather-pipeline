"""Unit test ingestion.extract tanpa internet: memakai fixture asli dan server HTTP
lokal."""

import copy
import gzip
import json
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from ingestion import config, extract

FIXTURE_FILE = Path(__file__).resolve().parent / "fixtures" / "open_meteo_forecast.json"
# 23:30 UTC tanggal 3 = 06:30 WIB tanggal 4 -> partisi bronze harus tanggal 3 (UTC)
INGESTED_AT = datetime(2026, 12, 3, 23, 30, 5, tzinfo=timezone.utc)

@pytest.fixture
def sample():
    return json.loads(FIXTURE_FILE.read_text(encoding="utf-8"))

@pytest.fixture
def locations():
    return config.load_locations()

@pytest.fixture
def fake_api(sample):
    """Server HTTP lokal. Isi state["statuses] untuk membalas error dulu, lalu 200 + 
    fixture."""
    state = {"statuses": [], "calls": 0}
    body = json.dumps(sample).encode()
    
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            state["calls"] += 1
            status = state["statuses"].pop(0) if state["statuses"] else 200
            payload = body if status == 200 else b'{"error":true,"reason":"test"}'
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(payload)
        
        def log_message(self, *args):
            pass # jangan mengotori output pytest
    
    server = HTTPServer(("127.0.0.1", 0), Handler) # port 0 = pilih port kosong otomatis
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    state["url"] = f"http://127.0.0.1:{server.server_port}/v1/forecast"
    yield state
    server.shutdown()
    server.server_close()
    
def test_build_params_keeps_file_order(locations):
    params = extract.build_params(locations)
    assert params["latitude"].split(",")[0] == "-6.2088"
    assert params["longitude"].split(",")[-1] == "112.6326"
    assert params["timezone"] == "Asia/Jakarta"
    assert params["forecast_days"] == 3
    
def test_validate_maps_real_fixture(sample, locations):
    assert extract.validate_response(sample, locations) == [1, 2, 3, 4, 5]
    
@pytest.mark.parametrize(
    "break_response, massage",
    [
        (lambda d: d.pop(), "expected 5 items, got 4"),
        (lambda d: d.reverse(), "nearest to Malang"),
        (lambda d: d[0]["hourly"].pop("precipitation_probability"), r"hourly missing \['precipitation_probability'\]"),
        (lambda d: d[2]["daily"]["sunset"].pop(), "!= 3 rows"),
        (lambda d: d[1].update(utc_offset_seconds=0), "utc_offset_seconds=0"),
    ],
    ids=["missing-item", "reversed-order", "missing-variable", "short-array", "wrong-offset"],
)

def test_validate_rejects_broken_response(sample, locations, break_response, massage):
    broken = copy.deepcopy(sample)
    break_response(broken)
    with pytest.raises(extract.ContractError, match=massage):
        extract.validate_response(broken, locations)
        
def test_bronze_path_uses_utc_date(tmp_path):
    path = extract.bronze_path(INGESTED_AT, tmp_path)
    assert path.relative_to(tmp_path).as_posix() == "ingest_date=2026-12-03/run_20261203T233005Z.json.gz"
    
def test_write_bronze_roundtrip_and_write_once(tmp_path, sample):
    envelope = extract.make_envelope(sample, [1, 2, 3, 4, 5], "http://test", {"forecast_days": 3}, INGESTED_AT)
    path = extract.write_bronze(envelope, extract.bronze_path(INGESTED_AT, tmp_path))
    with gzip.open(path, "rt", encoding="utf-8") as f:
        stored = json.load(f)
    assert stored == envelope
    assert stored["response"] == sample # respons disimpan apa adanya
    with pytest.raises(FileExistsError):
        extract.write_bronze(envelope, path)
    assert list(path.parent.glob("*.tmp")) == []

def test_fetch_retries_transient_errors(fake_api, locations):
    fake_api["statuses"] = [503, 503]
    session = extract.build_session(total_retries=3, backoff_factor=0)
    data, info = extract.fetch_forecast(session, fake_api["url"], extract.build_params(locations))
    assert fake_api["calls"] == 3
    assert len(data) == 5
    
def test_fetch_gives_up_after_retries(fake_api, locations):
    fake_api["statuses"] = [503] * 5
    session = extract.build_session(total_retries=2, backoff_factor=0)
    with pytest.raises(RuntimeError, match="HTTP 503"):
        extract.fetch_forecast(session, fake_api["url"], extract.build_params(locations))
    assert fake_api["calls"] == 3 # 1 request awal + 2 retry
    
def test_fetch_does_not_retry_client_error(fake_api, locations):
    fake_api["statuses"] = [400]
    session = extract.build_session(total_retries=3, backoff_factor=0)
    with pytest.raises(RuntimeError, match="HTTP 400"):
        extract.fetch_forecast(session, fake_api["url"], extract.build_params(locations))
    assert fake_api["calls"] == 1
    
def test_run_extract_end_to_end(fake_api, tmp_path):
    session = extract.build_session(backoff_factor=0)
    path = extract.run_extract(base_url=fake_api["url"], bronze_dir=tmp_path, session=session, now=INGESTED_AT)
    assert path.relative_to(tmp_path).as_posix() == "ingest_date=2026-12-03/run_20261203T233005Z.json.gz"
    with gzip.open(path, "rt", encoding="utf-8") as f:
        envelope = json.load(f)
    assert envelope["run_id"] == "20261203T233005Z"
    assert envelope["ingested_at"] == "2026-12-03T23:30:05+00:00"
    assert envelope["location_ids"] == [1, 2, 3, 4, 5]
    assert len(envelope["response"]) == 5
    