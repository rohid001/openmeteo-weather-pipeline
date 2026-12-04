"""Extract: fetch ramalan Open-Meteo untuk semua lokasi dalam 1 request,
validasi strukturnya sesuai data contract, lalu simpan ke bronze (JSON gzip).

Jalankan dari root project: python -m ingestion.extract
"""

import gzip
import json
import logging
import math
import os
import time
from datetime import datetime, timezone

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ingestion import config

logger = logging.getLogger(__name__)

RETRY_STATUSES = (429, 500, 502, 503, 504)

class ContractError(ValueError):
    """Respons API tidak sesuai data contract; run harus gagal."""
    
# ---------- Tahap A: HTTP client dengan retry ----------

def build_params(locations):
    """Semua koordinat dalam 1 request; urutan = urutan config/locations.csv."""
    return {
        "latitude": ",".join(str(loc["latitude"]) for loc in locations),
        "longitude": ",".join(str(loc["longitude"]) for loc in locations),
        "current": ",".join(config.CURRENT_VARS),
        "hourly": ",".join(config.HOURLY_VARS),
        "daily": ",".join(config.DAILY_VARS),
        "timezone": config.TIMEZONE,
        "forecast_days": config.FORECAST_DAYS,
    }
    
def build_session(total_retries=3, backoff_factor=2.0):
    """Session yang otomatis mengulang request bila error sementara (429/5xx, koneksi
    putus)."""
    retry = Retry(
        total = total_retries,
        backoff_factor=backoff_factor,
        status_forcelist=RETRY_STATUSES,
        allowed_methods=frozenset({"GET"}),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry)
    session = requests.Session()
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session

def fetch_forecast(session, base_url, params, timeout=config.REQUEST_TIMEOUT_SECONDS):
    """Kirim request; kembalikan (list repons, info waktu dan ukuran)."""
    started = time.perf_counter()
    response = session.get(base_url, params=params, timeout=timeout)
    elapsed_ms = (time.perf_counter() - started) * 1000
    if not response.ok:
        # Setelah retry habis (atau error 4xx), alasan dari Open-Meteo ada di body JSON
        raise RuntimeError(f"HTTP {response.status_code}: {response.text[:300]}")
    data = response.json()
    if isinstance(data, dict):
        data = [data]
    return data, {"elapsed_ms": round(elapsed_ms), "bytes": len(response.content)}

# ---------- Tahap B: validasi struktur dan pemetaan lokasi ----------

def haversine_km(lat1, lon1, lat2, lon2):
    """Jarak dua titik di permukaan bumi (km)."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))

def validate_response(data, locations):
    """Cek struktur respons sesuai data contract (bagian 2-3).
    
    Kembalikan list location_id sesuai urutan repons. Melempar ContractError
    bila ada yang tidak sesuai, supaya data rusak tidak pernah masuk ke bronze.
    """
    if len(data) != len(locations):
        raise ContractError(f"expected {len(locations)} items, got {len(data)}")
    required = {"current": config.CURRENT_VARS, "hourly":config.HOURLY_VARS, "daily": config.DAILY_VARS}
    location_ids = []
    for index, (loc, item) in enumerate(zip(locations, data)):
        city = loc["city"]
        if item.get("utc_offset_seconds") != config.UTC_OFFSET_SECONDS:
            raise ContractError(f"{city}: utc_offset_seconds={item.get('utc_offset_seconds')}")
        for block, names in required.items():
            values = item.get(block)
            if values is None:
                raise ContractError(f"{city}: block '{block}' missing")
            missing = [name for name in ["time", *names] if name not in values]
            if missing:
                raise ContractError(f"{city}: {block} missing {missing}")
            expected = config.EXPECTED_ROWS.get(block)
            if expected is not None:
                wrong = [name for name in ["time", *names] if len(values[name]) != expected]
                if wrong:
                    raise ContractError(f"{city}: {block} arrays {wrong} != {expected} rows")
        distances = [
            haversine_km(other["latitude"], other["longitude"], item["latitude"], item["longitude"]) 
            for other in locations
        ]
        nearest = distances.index(min(distances))
        if nearest != index or distances[index] > config.MAX_GRID_DISTANCE_KM:
            raise ContractError(
                f"item {index}: grid point nearest to {locations[nearest]['city']} "
                f"({distances[nearest]:.1f} km), expected {city}"
            )
        location_ids.append(loc["location_id"])
    return location_ids

# ---------- Tahap C: bronze (write-once, atomik) dan satu run lengkap ----------

def make_envelope(data, location_ids, base_url, params, ingested_at):
    """Bungkus respons mentah (tidak diubah) dengan metadata run."""
    return {
        "run_id": ingested_at.strftime("%Y%m%dT%H%M%SZ"),
        "ingested_at": ingested_at.isoformat(),
        "source": {"endpoint": base_url, "params": params},
        "location_ids": location_ids,
        "response": data,
    }
    
def bronze_path(ingested_at, bronze_dir=config.BRONZE_DIR):
    """Partisi memakai tanggal UTC (data contract bagian 5)."""
    return bronze_dir / f"ingest_date={ingested_at:%Y-%m-%d}" / f"run_{ingested_at:%Y%m%dT%H%M%SZ}.json.gz"

def write_bronze(envelope, path):
    """Tulis sekali: gagal bila file sudah ada; tulis ke .tmp lalu rename supaya tidak ada file setengah jadi."""
    if path.exists():
        raise FileExistsError(f"bronze file already exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    with gzip.open(tmp_path, "wt", encoding="utf-8") as f:
        json.dump(envelope, f, separators=(",", ":"), ensure_ascii=False)
    os.replace(tmp_path, path)
    return path

def run_extract(base_url=config.OPEN_METEO_BASE_URL, bronze_dir=config.BRONZE_DIR, session=None, now=None):
    """Satu run extract: request -> validasi -> bronze. Kembalikan path file bronze."""
    locations = config.load_locations()
    params = build_params(locations)
    ingested_at = (now or datetime.now(timezone.utc)).replace(microsecond=0)
    session = session or build_session()
    
    data, info = fetch_forecast(session, base_url, params)
    location_ids = validate_response(data, locations)
    envelope = make_envelope(data, location_ids, base_url, params, ingested_at)
    path = write_bronze(envelope, bronze_path(ingested_at, bronze_dir))
    
    n_hourly = sum(len(item["hourly"]["time"]) for item in data)
    n_daily = sum(len(item["daily"]["time"]) for item in data)
    logger.info(
        "run_id=%s records=%d (current=%d hourly=%d daily=%d) http_ms=%d response_kb=%.1f",
        envelope["run_id"], len(data) + n_hourly + n_daily, len(data), n_hourly, n_daily,
        info["elapsed_ms"], info["bytes"] / 1024,
    )
    logger.info("bronze file: %s (%.1f KB)", path.name, path.stat().st_size / 1024)
    return path

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    run_extract()