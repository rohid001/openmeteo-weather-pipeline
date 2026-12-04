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