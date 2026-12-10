# Architecture — Open-Meteo weather pipeline

## Overview

Every hour the pipeline pulls a 3-day forecast for 5 cities in Java from Open-Meteo in **one** HTTP request, keeps the raw response, loads it into PostgreSQL and models it with dbt into a star schema that Power BI reads.

```
Open-Meteo API (1 GET, 5 cities)
   │  ingestion/extract.py   map location_id, validate contract
   ▼
Bronze: data/bronze/open_meteo/ingest_date=YYYY-MM-DD/run_<ts>.json.gz   (immutable)
   │  ingestion/load_raw.py  upsert per location × fetch hour, --replay
   ▼
PostgreSQL warehouse
   ├── raw       open_meteo_responses (JSONB payload + metadata)
   ├── staging   stg_current_weather, stg_hourly_forecasts, stg_daily_forecasts (dbt views, unnest arrays)
   │             locations, wmo_weather_codes (dbt seeds from config/)
   └── marts     dim_locations, dim_weather_codes, dim_date,
                 fact_current_weather, fact_hourly_forecasts,
                 fact_hourly_forecast_snapshots, fact_daily_forecasts,
                 mart_* (analytics, Fase 8)
   ▼
Power BI (role bi_reader, reads marts only)
```

## Runtime environments

| | Local (Fase 0–7) | Cloud (Fase 7b) |
|---|---|---|
| Scheduler | Airflow 3, LocalExecutor, in Docker | GitHub Actions `schedule` (hourly) |
| Warehouse | `postgres:17` container, host port 5434 | Neon Postgres (Free plan) |
| Bronze | local folder `data/bronze/` | none (runner is ephemeral); `raw` table is the archive |
| Code | `ingestion/` + `dbt/weather/` | same code, credentials from GitHub Secrets |

All connection settings come from environment variables, so the same code runs in both places.

## One run

1. **extract** — call the API, check the response against the data contract, map items to `location_id`, write one bronze file.
2. **load** — read the bronze file, upsert one row per location into `raw.open_meteo_responses`.
3. **dbt build** — rebuild staging views, merge new rows into the facts, run all data tests.

A run fails loudly at the first broken step; no step writes partial data.

## Design decisions

| Decision | Why | Rejected alternative |
|---|---|---|
| One multi-location request per run | 1 HTTP call instead of 5; ~7.5 weighted calls/run, ~180/day of a 10,000/day free quota | one request per city |
| Bronze = raw JSON (gzip) | the response is nested arrays; keeping it untouched allows exact replay and keeps flattening in dbt | Parquet (needs flattening in Python or JSON-as-text) |
| Keep every forecast version (`fact_hourly_forecast_snapshots`) | forecast accuracy needs what was predicted 1–48 h earlier; overwriting loses it | latest forecast only |
| Hourly batch, no Kafka | 380 records/hour, one consumer; `current` only changes every 15 min (two pulls 1 min apart were identical) | Kafka streaming |
| `catchup=False`, recovery by bronze replay | the API only serves the forecast issued now; past hours cannot be re-fetched | Airflow backfill |
| dbt v1 (`dbt-core` 1.12 + `dbt-postgres` 1.11) | dbt v2 does not list Postgres as a supported adapter yet | dbt v2 |
| Local times stored as `timestamp`, pipeline times as `timestamptz` | the API returns WIB without offset and WIB has no DST | converting everything to UTC |
| Cloud on GitHub Actions + Neon Free | runs while the PC is off at zero cost | Oracle Always Free VM (idle reclaim), paid VPS |

## Known limitations

- `current` values are model output (15-minute data), not station observations; "accuracy" means agreement between earlier forecasts and the latest model analysis.
- Hours missed while the scheduler is down cannot be recovered.
- GitHub Actions schedules are best effort; some runs start late or are skipped.