"""Layihə konfiqurasiyası: yollar və DB parametrləri (ENV dəyişənlərindən)."""
import os
from pathlib import Path

BASE_DIR = Path(os.getenv("ETL_BASE_DIR", Path(__file__).resolve().parents[2]))
RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
LOG_DIR = BASE_DIR / "logs"
OUTPUT_DIR = BASE_DIR / "output"
CHART_DIR = OUTPUT_DIR / "charts"
SQL_DIR = BASE_DIR / "sql"

PG = {
    "user": os.getenv("POSTGRES_USER", "etl_user"),
    "password": os.getenv("POSTGRES_PASSWORD", "etl_pass"),
    "db": os.getenv("POSTGRES_DB", "etl_db"),
    "host": os.getenv("POSTGRES_HOST", "localhost"),
    "port": os.getenv("POSTGRES_PORT", "5432"),
}


def db_url() -> str:
    return (
        f"postgresql+psycopg2://{PG['user']}:{PG['password']}"
        f"@{PG['host']}:{PG['port']}/{PG['db']}"
    )


# CBAR (Azərbaycan Mərkəzi Bankı) rəsmi məzənnə XML API-si
CBAR_URL = "https://www.cbar.az/currencies/{date}.xml"
MIN_RECORDS = 5000
