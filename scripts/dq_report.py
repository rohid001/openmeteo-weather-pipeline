"""Ringkasan hasil dbt (data quality report) dari target/run_results.json.

Setiap `dbt build` atau `dbt test` menulis run_results.json berisi status
setiap model, seed, dan test. Script ini merangkumnya menjadi tabel singkat:
jumlah per jenis dan status, lalu daftar test yang tidak lulus.

Jalankan dari root project setelah `python -m ingestion.run_dbt build`:
    python -m scripts.dq_report
    python -m scripts.dq_report --markdown      # tabel markdown (untuk metrics/CI)

Exit code 1 bila ada test berstatus fail atau error (warn tidak menggagalkan).
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from ingestion import config

RUN_RESULTS_FILE = config.PROJECT_ROOT / "dbt" / "weather" / "target" / "run_results.json"
NOT_PASSING = ("fail", "error", "warn")

def load_run_results(path=RUN_RESULTS_FILE):
    """Baca run_results.json; beri pesan jelas bila dbt belum pernah dijalankan."""
    path = Path(path)
    if not path.exists():
        raise SystemExit(f"{path} not found; run python -m ingestion.run_dbt build first")
    return json.loads(path.read_text(encoding="utf-8"))

def resource_type(unique_id):
    """'test.weather.not_null_x' -> 'test'."""
    return unique_id.split(".", 1)[0]

def short_name(unique_id):
    """'test.weather.not_null_x.1a2b3c' -> 'not_null_x' (tanpa nama project dan hash)."""
    parts = unique_id.split(".")
    return parts[2] if len(parts) > 2 else unique_id

def summarize(run_results):
    """Hitung jumlah per (jenis, status), misalnya {('tests', 'pass'): 62}."""
    return Counter(
        (resource_type(result["unique_id"]), result["status"])
        for result in run_results["results"]
    )
    
def not_passing_tests(run_results):
    """Test berstatus warn/fail/error, diurutkan dari yang paling parah."""
    order = {status: rank for rank, status in enumerate(("error", "fail", "warn"))}
    tests = [
        {
            "name": short_name(result["unique_id"]),
            "status": result["status"],
            "failures": result.get("failures"),
            "message": result.get("message") or "",
        }
        for result in run_results["results"]
        if resource_type(result["unique_id"]) == "test" and result["status"] in NOT_PASSING
    ]
    return sorted(tests, key=lambda test: (order[test["status"]], test["name"]))

def exit_code(run_results):
    """1 bila ada node yang fail/error; warn dianggap lulus."""
    return 1 if any(result["status"] in ("fail", "error") for result in run_results["results"]) else 0

def format_text(run_results):
    counts = summarize(run_results)
    lines = [f"dbt {run_results['args'].get('which', '?')} at {run_results['metadata']['generated_at']}"]
    for (kind, status), count in sorted(counts.items()):
        lines.append(f" {kind:<6} {status:<8} {count:>4}")
    problems = not_passing_tests(run_results)
    lines.append(f"not passing tests: {len(problems)}")
    for test in problems:
        lines.append(f" {test['status'].upper():<5} {test['name']} (rows={test['failures']})")
    return "\n".join(lines)

def format_markdown(run_results):
    counts = summarize(run_results)
    lines = ["| Type | Status | Count |", "|---|---|---|"]
    lines += [f"| {kind} | {status} | {count} |" for (kind, status), count in sorted(counts.items())]
    problems = not_passing_tests(run_results)
    if problems:
        lines += ["", "| Test | Status | Rows |", "|---|---|---|"]
        lines += [f"| {test['name']} | {test['status']} | {test['failures']} |" for test in problems]
    return "\n".join(lines)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Summarize dbt run_results.json")
    parser.add_argument("path", nargs="?", default=RUN_RESULTS_FILE, help="lokasi run_results.json")
    parser.add_argument("--markdown", action="store_true", help="cetak sebagai tabel Markdown")
    args = parser.parse_args()
    
    results = load_run_results(args.path)
    print(format_markdown(results) if args.markdown else format_text(results))
    raise SystemExit(exit_code(results))