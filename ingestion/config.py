"""Konfigurasi bersama paket ingestion: path, parameter API, dan daftar lokasi.

Semua nilai yang berbeda antar environment (lokal, Airflow, GitHub Actions)
dibaca dari environment variable, dengan nilai default untuk lokal.
"""

import csv
import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

LOCATIONS_FILE = PROJECT_ROOT / "config" / "locations.csv"
BRONZE_DIR = Path(os.getenv("BRONZE_DIR") or PROJECT_ROOT / "data" / "bronze" / "open_meteo")
OPEN_METEO_BASE_URL = os.getenv("OPEN_METEO_BASE_URL") or "https://api.open-meteo.com/v1/forecast"

TIMEZONE = "Asia/Jakarta"
UTC_OFFSET_SECONDS = 7 * 3600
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
EXPECTED_ROWS = {"hourly": FORECAST_DAYS * 24, "daily": FORECAST_DAYS}
MAX_GRID_DISTANCE_KM = 10.0
REQUEST_TIMEOUT_SECONDS = 30

def load_locations(path=LOCATIONS_FILE):
    """Baca daftar kota; urutan baris = urutan koordinat di request."""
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
    
if __name__== "__main__":
    print(f"PROJECT_ROOT        : {PROJECT_ROOT}")
    print(f"BRONZE_DIR          : {BRONZE_DIR}")
    print(f"OPEN_METEO_BASE_URL : {OPEN_METEO_BASE_URL}")
    print(f"EXPECTED_ROWS       : {EXPECTED_ROWS}")
    print(f"Locations           : {[loc['city'] for loc in load_locations()]}")