import csv
from pathlib import Path

LOCATIONS_FILE = Path(__file__).resolve().parents[1] / "config" / "locations.csv"


def read_rows():
    with LOCATIONS_FILE.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))
    
def test_five_unique_locations():
    rows = read_rows()
    ids = [int(row["location_id"]) for row in rows]
    assert len(rows) == 5
    assert len(set(ids)) == 5
    
def test_coordinates_inside_java_island():
    # Kotak batas kasar pulai Jawa: lintang -9 s.d. -5.5, bujur 105 s.d. 115
    for row in read_rows():
        assert -9.0 <= float(row["latitude"]) <= -5.5, row['city']
        assert 105.0 <= float(row["longitude"]) <= 115.0, row["city"]
        