import pandas as pd
import pytest

from src.etl.quality import DataQualityError, run_quality_checks


def _tables(n_orders=3):
    cu = pd.DataFrame({"customer_id": [1, 2], "email": ["a@x.az", "b@x.az"], "phone": ["+994501234567"] * 2})
    pr = pd.DataFrame({"product_id": [1], "unit_price_azn": [10.0]})
    od = pd.DataFrame({
        "order_id": list(range(n_orders)), "customer_id": [1] * n_orders, "product_id": [1] * n_orders,
        "order_date": [pd.Timestamp("2024-05-01").date()] * n_orders, "quantity": [2] * n_orders,
        "unit_price_azn": [10.0] * n_orders, "discount": [0.0] * n_orders, "total_amount_azn": [20.0] * n_orders,
        "status": ["delivered"] * n_orders, "payment_method": ["card"] * n_orders, "currency": ["AZN"] * n_orders})
    return {"customers": cu, "products": pr, "orders": od}


def test_all_pass():
    checks = run_quality_checks(_tables(), raw_total=6000)
    assert all(c.passed for c in checks)


def test_min_records_fails():
    with pytest.raises(DataQualityError):
        run_quality_checks(_tables(), raw_total=100)


def test_duplicate_order_detected():
    t = _tables()
    t["orders"].loc[1, "order_id"] = 0
    with pytest.raises(DataQualityError, match="order_id_unique"):
        run_quality_checks(t, raw_total=6000)


def test_orphan_fk_detected():
    t = _tables()
    t["orders"].loc[0, "customer_id"] = 42
    with pytest.raises(DataQualityError, match="fk_customer_exists"):
        run_quality_checks(t, raw_total=6000)


def test_inconsistent_total_detected():
    t = _tables()
    t["orders"].loc[0, "total_amount_azn"] = 999.0
    with pytest.raises(DataQualityError, match="total_amount_consistent"):
        run_quality_checks(t, raw_total=6000)
