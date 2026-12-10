"""ETL orkestratoru: Extract -> Transform -> Quality -> Load -> Post-check. Xəta idarəetməsi və run log-u ilə."""
import sys
import traceback

from . import generate_data
from .config import PROCESSED_DIR, RAW_DIR
from .extract import ExtractError, extract_all
from .load import get_engine, init_schema, load_all, post_load_checks
from .logger import get_logger
from .quality import DataQualityError, checks_to_records, run_quality_checks
from .transform import transform_all

log = get_logger("etl.pipeline")


def run() -> int:
    log.info("=" * 70)
    log.info("ETL pipeline başladı")
    engine, run_id = None, None
    try:
        if not (RAW_DIR / "orders.csv").exists():
            log.info("Xam məlumat yoxdur -> generasiya olunur")
            generate_data.main()

        engine = get_engine()
        init_schema(engine)
        with engine.begin() as conn:
            run_id = conn.exec_driver_sql("INSERT INTO etl_run_log DEFAULT VALUES RETURNING run_id").scalar()

        raw = extract_all()
        raw_total = sum(len(raw[k]) for k in ("orders", "customers", "products"))

        t = transform_all(raw)
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
        for name in ("customers", "products", "orders", "rejects"):
            t[name].to_csv(PROCESSED_DIR / f"{name}_clean.csv" if name != "rejects" else PROCESSED_DIR / "rejected_orders.csv",
                           index=False)

        checks = checks_to_records(run_quality_checks(t, raw_total))
        loaded = load_all(engine, t, run_id, checks)
        post_load_checks(engine)

        with engine.begin() as conn:
            conn.exec_driver_sql(
                "UPDATE etl_run_log SET finished_at=NOW(), status='SUCCESS', rows_extracted=%s, rows_loaded=%s, rows_rejected=%s, message=%s WHERE run_id=%s",
                (raw_total, sum(loaded.values()), len(t["rejects"]), str(loaded), run_id))
        log.info("ETL uğurla bitdi (run_id=%s)", run_id)
        return 0
    except (ExtractError, DataQualityError, ConnectionError, RuntimeError) as e:
        log.error("ETL dayandırıldı: %s", e)
        _mark_failed(engine, run_id, str(e))
        return 1
    except Exception as e:  # gözlənilməz xəta
        log.error("Gözlənilməz xəta: %s\n%s", e, traceback.format_exc())
        _mark_failed(engine, run_id, repr(e))
        return 2


def _mark_failed(engine, run_id, msg: str) -> None:
    if engine is None or run_id is None:
        return
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("UPDATE etl_run_log SET finished_at=NOW(), status='FAILED', message=%s WHERE run_id=%s",
                                 (msg[:1000], run_id))
    except Exception as e:
        log.error("Run log yenilənə bilmədi: %s", e)


if __name__ == "__main__":
    sys.exit(run())
