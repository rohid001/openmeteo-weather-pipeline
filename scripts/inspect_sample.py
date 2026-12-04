"""Inspeksi sampel respons Open-Meteo untuk Fase 1.

Membaca file data/samples/probe_*.json, menampilkan struktur dan profil
nilainya sebagai dasar data contract, lalu (opsional) menyimpan salinan
ringkas sebagai fixture test.
"""

import argparse
import csv
import json
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SAMPLES_DIR = PROJECT_ROOT / "data" / "samples"
WMO_FILE = PROJECT_ROOT / "config" / "wmo_weather_codes.csv"
FIXTURE_FILE = PROJECT_ROOT / "tests" / "fixtures" / "open_meteo_forecast.json"
TIME_FORMAT = "%Y-%m-%dT%H:%M"
BLOCKS = ["current", "hourly", "daily"]
NON_NUMERIC = {"time", "interval", "sunrise", "sunset"}

# -------------- Tahap A: struktur respons --------------

def latest_sample(samples_dir=SAMPLES_DIR):
    """Ambil file probe_*.json terbaru (nama file memuat timestamp UTC, jadi urut abjad =
    urut waktu)."""
    files = sorted(samples_dir.glob("probe_*.json"))
    if not files :
        raise SystemExit(f"Tidak ada probe_*.json di {samples_dir}; jalankan scripts/probe_api.py dulu")
    return files[-1]

def load_sample(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else [data]

def describe_structure(data):
    """Tampilkan kunci tingkat atas, zona waktu, dan ukuran tiap blok."""
    first = data[0]
    print(f"Locations       : {len(data)}")
    print(f"Top-level keys  : {', '.join(sorted(first))}")
    print(
        f"Time zone       : {first['timezone']} ({first['timezone_abbreviation']}), "
        f"utc_offset_seconds={first['utc_offset_seconds']}"
    )
    for block in BLOCKS:
        values = first[block]
        if block == "current":
            n_vars = len(values) - 2 # tanpa time dan interval
            print(f"{block:<8}: {n_vars} vars, time={values['time']}, interval={values['interval']}s")
        else:
            lengths = {name: len(series) for name, series in values.items()}
            aligned = len(set(lengths.values())) == 1
            print(f"{block:<8}: {len(values) - 1} vars x {lengths['time']} rows, aligned={aligned}")
           
# -------------- Tahap B: profil nilai dan cek waktu --------------

def as_list(value):
    """Blok current berisi nilai tunggal; samakan dengan blok lain yang berisi list."""
    return value if isinstance(value, list) else [value]

def profile_values(data):
    """Min, max, dan jumlah null per variabel numerik, digabung untuk semua lokasi."""
    profile = {}
    for item in data:
        for block in BLOCKS:
            for name, raw in item[block].items():
                if name in NON_NUMERIC:
                    continue
                stats = profile.setdefault(f"{block}.{name}", {"n": 0, "nulls": 0, "min": None, "max": None})
                for value in as_list(raw):
                    stats["n"] += 1
                    if value is None:
                        stats["nulls"] += 1
                        continue
                    stats["min"] = value if stats["min"] is None else min(stats["min"], value)
                    stats["max"] = value if stats["max"] is None else max(stats["max"], value)
    return profile

def load_wmo_codes(path=WMO_FILE):
    with path.open(newline="", encoding="utf-8") as f:
        return {int(row["weather_code"]) for row in csv.DictReader(f)}
    
def check_times(item):
    """Ringkas rentang waktu hourly/daily satu lokasi."""
    hours = [datetime.strptime(t, TIME_FORMAT) for t in item["hourly"]["time"]]
    steps = {int((b - a).total_seconds() // 3600) for a, b in zip(hours, hours[1:])}
    daily = item["daily"]
    return{
        "hourly_first": item["hourly"]["time"][0],
        "hourly_last": item["hourly"]["time"][-1],
        "hourly_steps_h": sorted(steps),
        "daily_dates": daily["time"],
        "sunrise_0": daily["sunrise"][0],
        "sunset_0": daily["sunset"][0],
    }
    
# -------------- Tahap C: simpan fixture --------------

def save_fixture(data, path=FIXTURE_FILE):
    """Simpan salinan ringkas (tanpa indentasi) untuk test kontrak dan CI."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False) + "\n", encoding="utf-8")
    return path
            
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Inspect an Open-Meteo probe sample")
    parser.add_argument("path", nargs="?", type=Path, help="sample file (default: latest probe_*.json)")
    parser.add_argument("--save-fixture", action="store_true", help="save a compact copy to tests/fixtures/")
    args = parser.parse_args()
    
    path = args.path or latest_sample()
    data = load_sample(path)
    print(f"Sample          : {path.name}")
    describe_structure(data)
    
    print()
    print(f"{'variable':<35}{'n':>5}{'nulls':>7}{'min':>9}{'max':>9}")
    for key, stats in profile_values(data).items():
        print(f"{key:<35}{stats['n']:>5}{stats['nulls']:>7}{str(stats['min']):>9}{str(stats['max']):>9}")
        
    known = load_wmo_codes()
    seen = set()
    for item in data:
        seen |= set(as_list(item["current"]["weather_code"])) | set(item["hourly"]["weather_code"])
    print()
    print(f"Weather codes seen      : {sorted(seen)}")
    print(f"Unknown weather codes   : {sorted(seen-known) or 'none'}")
    for key, value in check_times(data[0]).items():
        print(f"{key:<21}: {value}")
        
    if args.save_fixture:
        fixture = save_fixture(data)
        size_kb = fixture.stat().st_size / 1024
        print(f"\nFixture saved         : {fixture.relative_to(PROJECT_ROOT).as_posix()} ({size_kb:.1f} KB)")