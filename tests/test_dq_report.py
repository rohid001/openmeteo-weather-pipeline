"""Test scripts/dq_report.py dengan run_results buatan (tanpa dbt dan database)"""

import json

import pytest

from scripts import dq_report

def make_run_results(*nodes):
    """nodes: tuple (unique_id, status, failures)."""
    return {
        "metadata": {"generated_at": "2026-12-16T03:58:26Z"},
        "args": {"which": "build"},
        "results": [
            {"unique_id": unique_id, "status": status, "failures": failures, "message": None}
            for unique_id, status, failures in nodes
        ],
    }
    
@pytest.fixture
def mixed_results():
    return make_run_results(
        ("model.weather.stg_current_weather", "success", None),
        ("seed.weather.locations", "success", None),
        ("test.weather.not_null_stg_current_weather_location_id.1a2b3c", "pass", 0),
        ("test.weather.assert_recent_fetch_hours_complete", "warn", 24),
        ("test.weather.accepted_range_stg_current_weather_temperature_2m__50__-10.9f8e7d", "fail", 1),
    )
    
def test_summarize_counts_by_type_and_status(mixed_results):
    counts = dq_report.summarize(mixed_results)
    
    assert counts[("model", "success")] == 1
    assert counts[("seed", "success")] == 1
    assert counts[("test", "pass")] == 1
    assert counts[("test", "warn")] == 1
    assert counts[("test", "fail")] == 1
    
def test_not_passing_tests_are_sorted_by_severity(mixed_results):
    problems = dq_report.not_passing_tests(mixed_results)
    
    assert [test["status"] for test in problems] == ["fail", "warn"]
    assert problems[0]["name"] == "accepted_range_stg_current_weather_temperature_2m__50__-10"
    assert problems[0]["failures"] == 1
    
@pytest.mark.parametrize(
    ("status", "expected"),
    [("pass", 0), ("warn", 0), ("fail", 1), ("error", 1)],
)
    
def test_exit_code_fails_only_on_fail_or_error(status, expected):
    results = make_run_results(("test.weather.some_test", status, 0))
    
    assert dq_report.exit_code(results) == expected

def test_markdown_lists_problems(mixed_results):
    markdown = dq_report.format_markdown(mixed_results)
    
    assert "| test | warn | 1 |" in markdown
    assert "| assert_recent_fetch_hours_complete | warn | 24 |" in markdown
    
def test_load_run_results_reads_file_and_reports_missing(tmp_path, mixed_results):
    path = tmp_path / "run_results.json"
    path.write_text(json.dumps(mixed_results), encoding="utf-8")
    
    assert dq_report.load_run_results(path)["args"]["which"] == "build"
    with pytest.raises(SystemExit, match="not found"):
        dq_report.load_run_results(tmp_path / "missing.json")