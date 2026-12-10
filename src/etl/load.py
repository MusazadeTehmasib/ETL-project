"""LOAD mərhələsi: PostgreSQL-ə idempotent yükləmə (ON CONFLICT DO NOTHING)."""
import time

import numpy as np
import pandas as pd
from psycopg2.extras import execute_values
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError

from .config import SQL_DIR, db_url
from .logger import get_logger

log = get_logger("etl.load")


def get_engine(retries: int = 15, delay: float = 3.0):
    """DB hazır olana qədər gözləyir (Docker Compose-da başlanğıc gecikməsi üçün)."""
    engine = create_engine(db_url(), pool_pre_ping=True)
    for attempt in range(1, retries + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            log.info("PostgreSQL bağlantısı uğurludur")
            return engine
        except OperationalError as e:
            log.warning("DB hazır deyil (cəhd %d/%d): %s", attempt, retries, str(e).splitlines()[0])
            time.sleep(delay)
    raise ConnectionError("PostgreSQL-ə qoşulmaq mümkün olmadı")


def init_schema(engine) -> None:
    ddl = (SQL_DIR / "schema.sql").read_text(encoding="utf-8")
    with engine.begin() as conn:
        conn.exec_driver_sql(ddl)
    log.info("Sxem hazırdır (CREATE IF NOT EXISTS)")


def _records(df: pd.DataFrame, cols: list[str]) -> list[tuple]:
    obj = df[cols].astype(object).where(df[cols].notna(), None)
    return [tuple(None if (v is pd.NaT or (isinstance(v, float) and np.isnan(v))) else v for v in row)
            for row in obj.itertuples(index=False, name=None)]


def upsert(conn, table: str, df: pd.DataFrame, pk: str) -> int:
    """Yalnız yeni sətirləri yazır; mövcud PK-lar atlanır. Faktiki əlavə olunan sətir sayını qaytarır."""
    cols = list(df.columns)
    before = conn.exec_driver_sql(f"SELECT COUNT(*) FROM {table}").scalar()
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES %s ON CONFLICT ({pk}) DO NOTHING"
    raw = conn.connection.cursor()
    execute_values(raw, sql, _records(df, cols), page_size=1000)
    raw.close()
    after = conn.exec_driver_sql(f"SELECT COUNT(*) FROM {table}").scalar()
    return after - before


def load_all(engine, t: dict, run_id: int, checks: list[dict]) -> dict:
    loaded = {}
    with engine.begin() as conn:  # vahid tranzaksiya: xəta olarsa tam rollback
        loaded["dim_customers"] = upsert(conn, "dim_customers", t["customers"], "customer_id")
        loaded["dim_products"] = upsert(conn, "dim_products", t["products"], "product_id")
        loaded["fact_orders"] = upsert(conn, "fact_orders", t["orders"], "order_id")

        rej = t["rejects"][["order_id", "reject_reason"]].copy()
        rej["order_id"] = rej["order_id"].astype(str)
        rej.insert(0, "run_id", run_id)
        for row in rej.itertuples(index=False):
            conn.exec_driver_sql(
                "INSERT INTO rejected_orders (run_id, order_id, reject_reason) VALUES (%s, %s, %s)", tuple(row))
        for c in checks:
            conn.exec_driver_sql(
                "INSERT INTO data_quality_results (run_id, check_name, table_name, severity, passed, failed_rows, details)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (run_id, c["check_name"], c["table_name"], c["severity"], c["passed"], c["failed_rows"], c["details"]))
    log.info("LOAD tamamlandı. Yeni əlavə olunan sətirlər: %s", loaded)
    return loaded


def post_load_checks(engine) -> dict:
    """Yükləmədən sonra DB səviyyəsində yoxlama."""
    q = {
        "orphan_orders": "SELECT COUNT(*) FROM fact_orders o LEFT JOIN dim_customers c USING (customer_id) WHERE c.customer_id IS NULL",
        "duplicate_order_ids": "SELECT COUNT(*) FROM (SELECT order_id FROM fact_orders GROUP BY 1 HAVING COUNT(*) > 1) d",
        "orders_total": "SELECT COUNT(*) FROM fact_orders",
    }
    with engine.connect() as conn:
        res = {k: conn.exec_driver_sql(v).scalar() for k, v in q.items()}
    log.info("Post-load yoxlama: %s", res)
    if res["orphan_orders"] or res["duplicate_order_ids"]:
        raise RuntimeError(f"Post-load yoxlama uğursuz: {res}")
    return res
