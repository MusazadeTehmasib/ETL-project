"""Məlumat keyfiyyəti yoxlamaları (yükləmədən əvvəl). Kritik uğursuzluq -> pipeline dayanır."""
from dataclasses import dataclass, asdict

import numpy as np
import pandas as pd

from .config import MIN_RECORDS
from .logger import get_logger

log = get_logger("etl.quality")


class DataQualityError(Exception):
    pass


@dataclass
class Check:
    check_name: str
    table_name: str
    severity: str  # "critical" | "warning"
    passed: bool
    failed_rows: int = 0
    details: str = ""


def _c(name, table, severity, failed, details=""):
    return Check(name, table, severity, bool(failed == 0), int(failed), details)


def run_quality_checks(t: dict, raw_total: int) -> list[Check]:
    cu, pr, od = t["customers"], t["products"], t["orders"]
    checks = [
        Check("min_5000_records_extracted", "all", "critical", bool(raw_total >= MIN_RECORDS),
              0 if raw_total >= MIN_RECORDS else MIN_RECORDS - raw_total, f"raw_total={raw_total}"),
        _c("customer_id_not_null", "dim_customers", "critical", cu["customer_id"].isna().sum()),
        _c("customer_id_unique", "dim_customers", "critical", cu["customer_id"].duplicated().sum()),
        _c("email_unique", "dim_customers", "critical", cu["email"].dropna().duplicated().sum()),
        _c("product_id_unique", "dim_products", "critical", pr["product_id"].duplicated().sum()),
        _c("price_positive", "dim_products", "critical", (pr["unit_price_azn"] <= 0).sum()),
        _c("order_id_unique", "fact_orders", "critical", od["order_id"].duplicated().sum()),
        _c("quantity_positive", "fact_orders", "critical", (od["quantity"] <= 0).sum()),
        _c("discount_in_range_0_0.5", "fact_orders", "critical", (~od["discount"].between(0, 0.5)).sum()),
        _c("fk_customer_exists", "fact_orders", "critical", (~od["customer_id"].isin(cu["customer_id"])).sum()),
        _c("fk_product_exists", "fact_orders", "critical", (~od["product_id"].isin(pr["product_id"])).sum()),
        _c("dates_in_expected_range", "fact_orders", "critical",
           (~pd.to_datetime(od["order_date"]).between("2023-01-01", "2026-12-31")).sum()),
    ]
    expected = np.round(od["quantity"] * od["unit_price_azn"] * (1 - od["discount"]), 2)
    checks.append(_c("total_amount_consistent", "fact_orders", "critical",
                     (~np.isclose(expected, od["total_amount_azn"], atol=0.01)).sum()))
    # Tamlıq (completeness) - xəbərdarlıq səviyyəsi
    for col in ("email", "phone"):
        miss = cu[col].isna().sum()
        checks.append(Check(f"{col}_completeness_ge_90pct", "dim_customers", "warning",
                            bool(miss / len(cu) <= 0.10), int(miss), f"missing={miss / len(cu):.1%}"))
    unknown_pay = (od["payment_method"] == "unknown").sum()
    checks.append(Check("payment_method_known_ge_90pct", "fact_orders", "warning",
                        bool(unknown_pay / len(od) <= 0.10), int(unknown_pay), f"unknown={unknown_pay / len(od):.1%}"))

    for c in checks:
        (log.info if c.passed else log.warning)("DQ %-34s %-14s %s failed=%d %s",
                                                 c.check_name, c.table_name, "OK " if c.passed else "FAIL",
                                                 c.failed_rows, c.details)
    critical_fail = [c for c in checks if not c.passed and c.severity == "critical"]
    if critical_fail:
        raise DataQualityError("Kritik keyfiyyət xətaları: " + ", ".join(c.check_name for c in critical_fail))
    return checks


def checks_to_records(checks: list[Check]) -> list[dict]:
    return [asdict(c) for c in checks]
