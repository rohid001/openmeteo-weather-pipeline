"""Jalankan dbt untuk project dbt/weather dengan koneksi dari .env.

dbt tidak membaca file .env sendiri. Modul ini mengimpor ingestion.config
(yang memuat .env), mengisi lokasi project dan profiles, lalu memanggil dbt
lewat API Python resminya (dbtrunner), jadi perintahnya sama di PowerShell,
Airflow, dan GitHub Actions.

Jalankan dari root project
    python -m ingestion.run_dbt debug
    python -m ingestion.run_dbt seed
    python -m ingestion.run_dbt build --select staging
"""

import os 
import sys

from ingestion import config

DBT_PROJECT_DIR = config.PROJECT_ROOT / "dbt" / "weather"

def run_dbt(args):
    """Jalankan perintah dbt (list argumen); kembalikan exit code 0 bila sukses."""
    # Selalu pakai project dan profiles.yml milik repo ini, walaupun di PC
    # sudah ada DBT_PROFILES_DIR dari project dbt lain (misalnya ~/.dbt)
    os.environ["DBT_PROJECT_DIR"] = str(DBT_PROJECT_DIR)
    os.environ["DBT_PROFILES_DIR"] = str(DBT_PROJECT_DIR)
    
    from dbt.cli.main import dbtRunner # import di sini agar env var di atas sudah terisi
    
    result = dbtRunner().invoke(list(args))
    if result.exception is not None:
        print(f"dbt error: {result.exception}", file=sys.stderr)
        return 2
    return 0 if result.success else 1

if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: python -m ingestion.run_dbt <dbt command> [options]")
    raise SystemExit(run_dbt(sys.argv[1:]))

