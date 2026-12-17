# Data contract — Open-Meteo weather pipeline

Version 1.0 · 2026-12-03 · enforced by `tests/test_contract.py` (source) and dbt tests (Fase 6).

## 1. Source

| Item | Value |
|---|---|
| Endpoint | `GET https://api.open-meteo.com/v1/forecast` |
| Locations | 5 rows of `config/locations.csv`, sent in file order as comma-separated `latitude` / `longitude` |
| Parameters | `current`: temperature_2m, relative_humidity_2m, apparent_temperature, precipitation, weather_code, wind_speed_10m · `hourly`: temperature_2m, precipitation_probability, precipitation, weather_code · `daily`: temperature_2m_max, temperature_2m_min, precipitation_sum, sunrise, sunset · `timezone=Asia/Jakarta` · `forecast_days=3` |
| Schedule | Every hour at minute 5 (local: Airflow; cloud: GitHub Actions, Fase 7b) |
| Volume per run | 1 HTTP request, ~18 KB, 380 records (5 current + 360 hourly + 15 daily) |
| License | CC BY 4.0, attribution "Weather data by Open-Meteo.com" required |

## 2. Response shape (what the source promises)

- The response is a JSON **list with one object per location**, in request order. It carries no `location_id`.
- Each object has `latitude`, `longitude` (grid-cell centre, not the requested point), `elevation`, `timezone` = `Asia/Jakarta`, `utc_offset_seconds` = 25200, and the blocks `current`, `hourly`, `daily` with matching `*_units`.
- `hourly`: 72 values per variable, hourly steps from 00:00 local today. `daily`: 3 values (today + 2 days).
- `current.time` is a quarter-hour (minute 0/15/30/45), `current.interval` = 900 s.
- All times are local WIB strings without offset: `YYYY-MM-DDTHH:MM` (dates `YYYY-MM-DD`).
- `weather_code` values belong to the WMO table in `config/wmo_weather_codes.csv` (29 codes).

## 3. Location mapping

`location_id` is assigned by position: response item *i* ↔ row *i* of `config/locations.csv`. The mapping is accepted only if, for every item, the nearest configured city to the returned grid point is city *i* (haversine). Otherwise the run fails; data is never silently swapped. Grid coordinates are stored for reference but never used as a join key.

## 4. Layers and tables

| Layer | Object | Grain (one row per …) | Key | Load rule |
|---|---|---|---|---|
| Bronze | `data/bronze/open_meteo/ingest_date=YYYY-MM-DD/run_<ingested_at>.json.gz` | run | `run_id` (= ingested_at, `YYYYMMDDTHHMMSSZ`) | write once, never modified |
| Raw | `raw.open_meteo_responses` | location × fetch hour | `(location_id, fetched_hour)` | upsert; a newer `ingested_at` replaces an older one, an older one never replaces a newer one |
| Silver | `staging.stg_current_weather` | location × fetch hour | `(location_id, fetched_hour)` | view over raw |
| Silver | `staging.stg_hourly_forecasts` | location × fetch hour × forecast hour | `(location_id, fetched_hour, forecast_time_local)` | view, unnest `hourly` arrays by position |
| Silver | `staging.stg_daily_forecasts` | location × fetch hour × forecast date | `(location_id, fetched_hour, forecast_date)` | view, unnest `daily` arrays by position |
| Silver | `staging.locations`, `staging.wmo_weather_codes` | location / WMO code | `location_id` / `weather_code` | dbt seed from `config/` (same files as Python) |
| Gold | `marts.dim_locations` | location | `location_id` | table from seed |
| Gold | `marts.dim_weather_codes` | WMO code | `weather_code` | table from seed |
| Gold | `marts.dim_date` | calendar date | `date_day` | table |
| Gold | `marts.fact_current_weather` | location × observation time | `(location_id, observed_at_local)` | incremental merge |
| Gold | `marts.fact_hourly_forecast_snapshots` | location × forecast hour × issue hour | `(location_id, forecast_time_local, issued_hour)` | incremental merge (history kept) |
| Gold | `marts.fact_hourly_forecasts` | location × forecast hour | `(location_id, forecast_time_local)` | incremental merge (latest issue wins) |
| Gold | `marts.fact_daily_forecasts` | location × forecast date | `(location_id, forecast_date)` | incremental merge (latest issue wins) |
| Gold | `marts.mart_*` (Fase 8) | defined per mart | — | table/view |

`fetched_hour` = `ingested_at` truncated to the hour; `issued_hour` in the snapshot fact is the same value. `lead_hours` = `forecast_time_local` − `issued_hour` converted to WIB. Because the hourly array always starts at 00:00 today, hours earlier than the fetch have a negative lead (−23 … −1); the snapshot fact keeps only `lead_hours >= 0` (0 … 71), the latest-forecast fact keeps all 72 hours.

## 5. Time rules

| Kind | Type | Suffix | Example |
|---|---|---|---|
| Times from the API (local WIB, no offset) | `timestamp` (without time zone) | `_local` | `forecast_time_local`, `observed_at_local`, `sunrise_local` |
| Dates from the API | `date` | `_date` / `date_day` | `forecast_date` |
| Pipeline times | `timestamptz` (stored UTC) | `_at` / `_hour` | `ingested_at`, `loaded_at`, `fetched_hour` |

- WIB = UTC+7 with no daylight saving, so `local = utc + 7 h` always holds; the contract test checks `utc_offset_seconds = 25200`.
- Bronze partitions use the **UTC** date of `ingested_at`; runs between 00:00 and 06:59 WIB land in the previous UTC date. This is intended.

## 6. Idempotency

- Extract: every run writes a new bronze file named by its own `run_id`; re-running creates a second file, never edits the first.
- Load: upsert on `(location_id, fetched_hour)`. Re-running inside the same hour keeps the newest payload; a run in a later hour is a new snapshot.
- Replay: loading every bronze file again, in any order, yields the same raw table (newest-wins rule).
- Gold: incremental models merge on the keys in section 4; a full refresh gives the same rows as incremental runs.
- Gold watermark: an incremental run picks raw rows with `loaded_at` newer than the newest `source_loaded_at` in the fact, then recomputes the affected keys from **all** issues, so a late-arriving older run never overwrites a newer issue.

## 7. Data quality rules

| Rule | Applies to | Severity |
|---|---|---|
| Keys not null and unique | every table, keys in section 4 | error |
| `location_id` exists in `dim_locations`; `weather_code` exists in `dim_weather_codes` | facts | error |
| Exactly 5 current, 360 hourly, 15 daily rows per `fetched_hour` | staging | error |
| Temperature −10 … 50 °C; apparent temperature −20 … 60 °C | current, hourly, daily | error |
| Relative humidity 0 … 100 %; precipitation probability 0 … 100 % (null allowed) | current, hourly | error |
| Precipitation ≥ 0 mm; wind speed ≥ 0 km/h | current, hourly, daily | error |
| `temperature_2m_min` ≤ `temperature_2m_max`; `sunrise` < `sunset` on the same date | daily | error |
| Newest `ingested_at` younger than 2 h | raw | warn (error after 6 h) |
| Every completed hour of the last 24 h has a fetch | raw | warn |

## 8. Change policy

- Extra keys in the response are ignored. A missing required key or a wrong array length fails the run at extract time (Fase 2).
- Adding a variable or a city = edit `config/` + this contract + `tests/test_contract.py` + the fixture, in one commit.