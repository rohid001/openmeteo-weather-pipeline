# Metrics log

Angka per fase. Dipakai untuk README dan CV.

## Fase 0 — Baseline (2026-12-02)

| Metric | Value |
|---|---|
| HTTP requests per run (5 kota) | 1 |
| Response time (probe) | 1110 ms (median of 3 runs: 1127, 1058, 1110) |
| Payload size | 18.3 KB |
| Records per run | 5 current + 360 hourly + 15 daily = 380 |
| Est. API weight per run / per day | 7.5 / 180 calls (limit 10,000) |
| Grid distance, max | 4.2 km (Surabaya, Malang) |
| Automated runs so far | 0 |
| Manual steps to get data for 5 cities | 1 script run (sebelumnya: buka 5 halaman cuaca) |
| pytest | 2 passed |
| pip-audit | No known vulnerabilities found |

## Fase 1 — Data contract (2026-12-03)

| Metric | Value |
|---|---|
| Tables with documented grain and key | 12 (bronze 1, raw 1, staging 3, dim 3, fact 4) |
| Data quality rules documented | 8 |
| Contract tests (tests/test_contract.py) | 18 passed |
| pytest total | 20 passed |
| Fixture | tests/fixtures/open_meteo_forecast.json, 17.9 KB (from probe_20261202T132746Z.json) |
| WMO codes in reference table | 29 |
| Weather codes seen in sample | [0, 1, 2, 3, 45, 51, 53, 55, 80, 81, 95] |
| Null precipitation_probability in sample | 0 / 360 |

## Fase 2 — Extract & bronze (2026-12-04)

| Metric | Value |
|---|---|
| HTTP requests per run | 1 (retry max 3 for 429/5xx, backoff 0 s, 4 s, 8 s) |
| Response size | 18.4 KB |
| Bronze file per run (gzip) | 3.0 KB |
| Bronze per day (24 runs, estimate) | 72 KB |
| Records per run | 5 current + 360 hourly + 15 daily = 380 |
| Contract checks at extract | item count, required variables, array lengths, UTC offset, location order |
| pytest total | 33 passed (13 new in tests/test_extract.py) |
| Network needed for tests | none (local fake API + real fixture) |

## Fase 3 — Load raw (2026-12-07)

| Metric | Value |
|---|---|
| Rows per bronze file | 5 (1 per location) |
| Load time per file | 325.3946 ms |
| Reload same file | inserted=0 updated=0 unchanged=5 |
| Newer run, same hour | inserted=0 updated=5 unchanged=0 |
| Older run after newer | unchanged=5 (newer payload kept) |
| Replay forward vs reverse | identical rows |
| raw.open_meteo_responses after replay | 10 rows, 2 fetch hour(s) |
| pytest total | 43 passed (10 new; 7 need the warehouse) |

## Fase 4 — dbt staging (2026-12-10)

| Metric | Value |
|---|---|
| dbt objects | 1 source, 2 seeds, 3 staging views, 18 data tests |
| Rows per fetch hour | current 5, hourly 360, daily 15 |
| Staging rows now | current 10, hourly 720, daily 30 (2 fetch hours) |
| Position check (latest fetch hour) | 1800 values, 0 mismatches |
| dbt build (wall time) | 3.6 s |
| Sabotage: array index off by one | 2 data tests fail (not_null temperature_2m, weather_code) |
| pytest total | 43 passed (unchanged) |

## Fase 5 — dbt marts (2026-12-16)

| Metric | Value |
|---|---|
| dbt objects | 3 dims, 4 incremental facts, 50 data tests (32 new) |
| Rows after first build | current 10, snapshots 620, hourly 600, daily 25 |
| Rebuild without new raw rows | MERGE 0 on all 4 facts |
| New fetch hour | MERGE current 5, snapshots 315, hourly 360, daily 15 |
| Late-arriving older run (5 Dec after 7 Dec) | Dec 7 keeps the 15:00 issue; snapshots +335 |
| Incremental vs full refresh | 7/7 tables identical (fingerprint, 2 demos) |
| dbt build (wall time) | 4.66 s |
| pytest total | 43 passed (unchanged) |

## Fase 6 — Data quality (2026-12-17)

| Metric | Value |
|---|---|
| dbt data tests | 63 (13 new: 11 accepted_range, 2 singular) |
| Tests by severity | 62 error, 1 warn |
| dbt build | PASS=74 WARN=1 (23 missing fetch hours until Fase 7) |
| Corrupted value (current temperature 99 °C) | accepted_range FAIL 1; fact_current_weather SKIP |
| Source freshness | ERROR STALE with 2-minute threshold (exit 1); PASS with 2 h / 6 h after extract + load |
| pytest total | 51 passed (8 new for dq_report) |