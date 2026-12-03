"""Probe Open-Meteo Forecast API untuk Fase 0.

Satu request HTTP GET untuk 5 kota, cek struktur response, lalu cata 
angka baseline (waktu respons, ukuran payload, jumlah record per run).
"""

import csv
import json
import math
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
LOCATIONS_FILE = PROJECT_ROOT / "config" / "locations.csv"
SAMPLES_DIR = PROJECT_ROOT / "data" / "samples"

DEFAULT_BASE_URL = "https://api.open-meteo.com/v1/forecast"
TIMEZONE = "Asia/Jakarta"
FORECAST_DAYS = 3
CURRENT_VARS = [
    "temperature_2m",
    "relative_humidity_2m",
    "apparent_temperature",
    "precipitation",
    "weather_code",
    "wind_speed_10m",
]

HOURLY_VARS = [
    "temperature_2m",
    "precipitation_probability",
    "precipitation",
    "weather_code",
]
DAILY_VARS = [
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_sum",
    "sunrise",
    "sunset",
]

# ------------ Tahap A: konfigurasi lokasi dan parameter request ------------

def load_locations(path=LOCATIONS_FILE):
    """Baca daftar kota dari CSV; urutan baris = urutan koordinat di request."""
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return [
        {
            "location_id": int(row["location_id"]),
            "city": row["city"],
            "latitude": float(row["latitude"]),
            "longitude": float(row["longitude"]),
        }
        for row in rows
    ]
    
def build_params(locations):
    """Gabungkan semua koordinat (dipisah koma) supaya cukup 1 request."""
    return {
        "latitude": ",".join(str(loc["latitude"]) for loc in locations),
        "longitude": ",".join(str(loc["longitude"]) for loc in locations),
        "current": ",".join(CURRENT_VARS),
        "hourly": ",".join(HOURLY_VARS),
        "daily": ",".join(DAILY_VARS),
        "timezone": TIMEZONE,
        "forecast_days": FORECAST_DAYS,
    }
    
def estimate_call_weight(n_locations):
    """Perkiraan bobot kuota: lokasi x (hari/14) x (variabel/10), minimal 1 per faktor."""
    n_vars = len(CURRENT_VARS) + len(HOURLY_VARS) + len(DAILY_VARS)
    return n_locations * max(1.0, FORECAST_DAYS / 14) * max(1.0, n_vars / 10)

# ----------- Tahap B: request dan validasi urutan lokasi ------------

def fetch_forecast(base_url, params):
    """Kirim 1 request GET; kembalikan (data, waktu_ms, ukuran_byte)."""
    started = time.perf_counter()
    response = requests.get(base_url, params=params, timeout=30)
    elapsed_ms = (time.perf_counter() - started) * 1000
    if not response.ok:
        # Open-Meteo mengirim alasan error di body JSON: {"error": true, "reason": "..."}
        raise RuntimeError(f"HTTP {response.status_code}: {response.text[:300]}")
    data = response.json()
    # 1 lokasi -> dict, banyak lokasi -> list; samakan jadi list
    if isinstance(data, dict):
        data = [data]
    return data, elapsed_ms, len(response.content)

def haversine_km(lat1, lon1, lat2, lon2):
    """Jarak dua titik di permukaan bumi (km)"""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))

def match_locations(locations, data):
    """Pasangkan respons ke location_id berdasarkan urutan, lalu pastikan
    titik grid tiap respons memang paling dekat ke kota pada urutan yang sama."""
    if len(data) != len(locations):
        raise ValueError(f"Jumlah respons {len(data)} != jumlah lokasi {len(locations)}")
    matched = []
    for index, (loc, item) in enumerate(zip(locations, data)):
        distance = [
            haversine_km(other["latitude"], other["longitude"], item["latitude"], item["longitude"])
            for other in locations
        ]
        nearest = distance.index(min(distance))
        if nearest != index:
            raise ValueError(
                f"Response ke-{index} paling dekat ke {locations[nearest]['city']}, bukan {loc['city']}"
            )
        matched.append({**loc, "grid_distance_km": distance[index], "payload": item})
    return matched

# ----------- Tahap C: simpan sampel dan catat baseline ------------

def save_sample(data, ingested_at):
    """Simpan respons mentah sebagai sampel untuk fase berikutnya."""
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    path = SAMPLES_DIR / f"probe_{ingested_at:%Y%m%dT%H%M%S}Z.json"
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path

if __name__ == "__main__":
    load_dotenv(PROJECT_ROOT / ".env")
    base_url = os.getenv("OPEN_METEO_BASE_URL", DEFAULT_BASE_URL)
    
    locations = load_locations()
    params = build_params(locations)
    ingested_at = datetime.now(timezone.utc)
    data, elapsed_ms, size_bytes = fetch_forecast(base_url, params)
    matched = match_locations(locations, data)
    
    print(f"{'id':>2}  {'city':<11}{'grid_km':>8}{'elev_m':>8}  {'current_time':<17}{'temp_c':>7}{'hourly':>7}{'daily':>6}")
    for row in matched:
        payload = row["payload"]
        print(
            f"{row['location_id']:>2}  {row['city']:<11}"
            f"{row['grid_distance_km']:>8.1f}{payload['elevation']:>8.0f}  "
            f"{payload['current']['time']:<17}{payload['current']['temperature_2m']:>7.1f}"
            f"{len(payload['hourly']['time']):>7}{len(payload['daily']['time']):>6}"
        )
    
    n_current = len(matched)
    n_hourly = sum(len(row["payload"]["hourly"]["time"]) for row in matched)
    n_daily = sum(len(row["payload"]["daily"]["time"]) for row in matched)
    weight = estimate_call_weight(len(locations))
    sample_path = save_sample(data, ingested_at)
    
    print()
    print("HTTP requests per run : 1")
    print(f"Response time         : {elapsed_ms:.0f} ms")
    print(f"Payload size          : {size_bytes / 1024:.1f} KB")
    print(f"Records per run       : {n_current} current + {n_hourly} hourly + {n_daily} daily = {n_current + n_hourly + n_daily}")
    print(f"Est. API weight/run   : {weight:.1f} calls -> {weight * 24:.0f} calls/day (limit 10000)")
    print(f"Sample saved          : {sample_path.relative_to(PROJECT_ROOT).as_posix()}")
    
    
    