"""Data contract test: fixture respons Open-Meteo harus memenuhi aturan di 
docs/data_contract.md"""

import csv
import json
import math
from datetime import datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_FILE = ROOT / "tests" / "fixtures" / "open_meteo_forecast.json"
LOCATIONS_FILE = ROOT / "config" / "locations.csv"
WMO_FILE = ROOT / "config" / "wmo_weather_codes.csv"

TIME_FORMAT = "%Y-%m-%dT%H:%M"
REQUIRED_VARS = {
    "current": {
        "time", "interval", "temperature_2m", "relative_humidity_2m",
        "apparent_temperature", "precipitation", "weather_code", "wind_speed_10m",
    },
    "hourly": {"time", "temperature_2m", "precipitation_probability", "precipitation", "weather_code"},
    "daily": {"time", "temperature_2m_max", "temperature_2m_min", "precipitation_sum", "sunrise", "sunset"},
}
EXPECTED_ROWS = {"hourly": 72, "daily": 3}
MAX_GRID_DISTANCE_KM = 10.0

def read_csv(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))
    
def parse_local(value):
    return datetime.strptime(value, TIME_FORMAT)

def as_list(value):
    return value if isinstance(value, list) else [value]

def distance_km(lat1, lon1, lat2, lon2):
    # Pendekatan equirectangular: cukup akurat untuk jarak di bawah 50 km
    x = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    y = math.radians(lat2 - lat1)
    return 6371.0 * math.hypot(x, y)

@pytest.fixture(scope="module")
def sample():
    return json.loads(FIXTURE_FILE.read_text(encoding="utf-8"))

@pytest.fixture(scope="module")
def locations():
    return read_csv(LOCATIONS_FILE)

def test_one_item_per_location_in_order(sample, locations):
    assert len(sample) == len(locations)
    for loc, item, in zip(locations, sample):
        d = distance_km(float(loc["latitude"]), float(loc["longitude"]), item["latitude"], item["longitude"])
        assert d <= MAX_GRID_DISTANCE_KM, loc["city"]

def test_required_variables_present(sample):
    for item in sample:
        for block, names in REQUIRED_VARS.items():
            missing = names - set(item[block])
            assert not missing, f"{block} missing {sorted(missing)}"
            
def test_arrays_aligned_with_time(sample):
    for item in sample:
        for block, expected in EXPECTED_ROWS.items():
            for name, series in item[block].items():
                assert len(series) == expected, f"{block}.{name}"
            
def test_local_time_rules(sample):
    for item in sample:
        assert item["timezone"] == "Asia/Jakarta"
        assert item["utc_offset_seconds"] == 25200
        hours = [parse_local(t) for t in item["hourly"]["time"]]
        assert (hours[0].hour, hours[0].minute) == (0, 0)
        assert all(b - a == timedelta(hours=1) for a, b in zip(hours, hours[1:]))
        assert parse_local(item["current"]["time"]).minute in (0, 15, 30, 45)
        assert item["current"]["interval"] == 900

def test_daily_dates_and_sun_times(sample):
    for item in sample:
        daily = item["daily"]
        first_day = parse_local(item["hourly"]["time"][0]).date()
        for i, day in enumerate(daily["time"]):
            date = datetime.strptime(day, "%Y-%m-%d").date()
            assert date == first_day + timedelta(days=i)
            sunrise, sunset = parse_local(daily["sunrise"][i]), parse_local(daily["sunset"][i])
            assert sunrise.date() == date == sunset.date()
            assert sunrise < sunset
            assert daily["temperature_2m_min"][i] <= daily["temperature_2m_max"][i]
            
@pytest.mark.parametrize(
    "block, name, low, high, nullable",
    [
        ("current", "temperature_2m", -10, 50, False),
        ("current", "apparent_temperature", -20, 60, False),
        ("current", "relative_humidity_2m", 0, 100, False),
        ("current", "precipitation", 0, 500, False),
        ("current", "wind_speed_10m", -10, 50, False),
        ("hourly", "temperature_2m", -10, 50, False),
        ("hourly", "precipitation_probability", 0, 100, True),
        ("hourly", "precipitation", 0, 500, False),
        ("daily", "temperature_2m_max", -10, 50, False),
        ("daily", "temperature_2m_min", -10, 50, False),
        ("daily", "precipitation_sum", 0, 1000, False),
    ],
)

def test_value_ranges(sample, block, name, low, high, nullable):
    for item in sample:
        for value in as_list(item[block][name]):
            if value is None:
                assert nullable, f"{block}.{name} is null"
                continue
            assert low <= value <= high, f"{block}.{name}={value}"

def test_weather_codes_known(sample):
    known = {int(row["weather_code"]) for row in read_csv(WMO_FILE)}
    for item in sample:
        seen = set(as_list(item["current"]["weather_code"])) | set(item["hourly"]["weather_code"])
        assert seen <= known, f"unknown code {sorted(seen - known)}"

def test_wmo_codes_unique():
    codes = [row["weather_code"] for row in read_csv(WMO_FILE)]
    assert len(codes) == 29
    assert len(codes) == len(set(codes))