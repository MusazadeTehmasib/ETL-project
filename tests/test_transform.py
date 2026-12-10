import numpy as np
import pandas as pd
import pytest

from src.etl.transform import (normalize_phone, parse_mixed_dates, transform_customers,
                               transform_orders, transform_products)

RATES = {"AZN": 1.0, "USD": 1.7, "EUR": 1.95}


def test_parse_mixed_dates():
    s = pd.Series(["2024-03-05", "05.03.2024", "05/03/2024", "2024/03/05", "garbage", None])
    out = parse_mixed_dates(s)
    assert out.iloc[:4].eq(pd.Timestamp("2024-03-05")).all()
    assert out.iloc[4:].isna().all()


@pytest.mark.parametrize("raw", ["+994501234567", "050 123 45 67", "994-50-123-4567", "(50) 1234567"])
def test_normalize_phone_valid(raw):
    assert normalize_phone(pd.Series([raw])).iloc[0] == "+994501234567"


def test_normalize_phone_invalid():
    assert normalize_phone(pd.Series(["123", None])).isna().all()


def _customers():
    return pd.DataFrame({
        "customer_id": [1, 1, 2, 3],
        "full_name": ["  aysel   aliyev ", "AYSEL ALIYEV", "Elnur Mammadov", "Test User"],
        "email": ["A@X.AZ", "a@x.az", "bad-email", "a@x.az"],
        "phone": ["0501234567", None, "x", "+994551112233"],
        "city": ["BAKU", "baku", "Gəncə", "Atlantis"],
        "registration_date": ["2023-01-01"] * 4,
        "segment": ["premium", None, "VIP", "regular"],
    })


def test_customers_dedup_and_standardize():
    out, stats = transform_customers(_customers())
    assert stats["duplicates_removed"] == 1
    assert out["customer_id"].is_unique
    assert out.loc[out.customer_id == 1, "full_name"].iloc[0] == "Aysel Aliyev"
    assert out.loc[out.customer_id == 1, "email"].iloc[0] == "a@x.az"
    assert pd.isna(out.loc[out.customer_id == 2, "email"].iloc[0])          # yanlış email -> NaN
    assert pd.isna(out.loc[out.customer_id == 3, "email"].iloc[0])          # təkrar email -> NaN
    assert set(out["city"]) == {"Baku", "Ganja", "Other"}
    assert out.loc[out.customer_id == 2, "segment"].iloc[0] == "VIP"


def test_products():
    df = pd.DataFrame({"product_id": ["1", "1", "2", "3"], "product_name": ["a", "a", "b", "c"],
                       "category": ["home", "home", "BOOKS", "x"], "brand": ["k"] * 4,
                       "unit_price_azn": ["10", "10", "-5", "abc"]})
    out, _ = transform_products(df)
    assert list(out["product_id"]) == [1]
    assert out["category"].iloc[0] == "Home"


def _orders():
    return pd.DataFrame({
        "order_id": ["1", "1", "2", "3", "4", "5", "6", "7"],
        "customer_id": ["1", "1", "1", "1", "1", "99", "1", "1"],
        "product_id": ["10"] * 8,
        "quantity": ["2", "2", "0", "1", "abc", "1", "1", "1"],
        "order_date": ["2024-01-01", "2024-01-01", "2024-01-02", "03.01.2024", "2024-01-04",
                       "2024-01-05", "bad", "2024-01-07"],
        "status": ["DELIVERED", "delivered", "shipped", "Pending", "shipped", "shipped", "shipped", "shipped"],
        "payment_method": ["card", "card", None, "cash", "card", "card", "card", "card"],
        "discount": ["0.1", "0.1", "0", "0.95", "0", "0", "0", "0"],
        "currency": ["AZN", "AZN", "AZN", "USD", "AZN", "AZN", "AZN", "AZN"],
        "unit_price": ["100", "100", "100", "58.82", "100", "100", "100", "10000"],
    })


def test_orders_rules():
    customers = pd.DataFrame({"customer_id": [1]})
    products = pd.DataFrame({"product_id": [10], "unit_price_azn": [100.0]})
    clean, rejects, stats = transform_orders(_orders(), customers, products, RATES)
    assert sorted(clean["order_id"]) == [1, 3]
    reasons = dict(zip(rejects["order_id"], rejects["reject_reason"]))
    assert reasons["2"] == "invalid_quantity" and reasons["5"] == "orphan_customer"
    assert rejects.loc[rejects.reject_reason == "duplicate_order_id", "order_id"].iloc[0] == "1"
    assert stats["rejected_duplicate_order_id"] == 1
    assert stats["rejected_invalid_quantity"] == 2     # 0 və "abc"
    assert stats["rejected_orphan_customer"] == 1
    assert stats["rejected_invalid_date"] == 1
    assert stats["rejected_price_outlier"] == 1
    assert stats["discount_corrected"] == 1
    o1 = clean.loc[clean.order_id == 1].iloc[0]
    assert o1["total_amount_azn"] == pytest.approx(180.0)           # 2*100*(1-0.1)
    o3 = clean.loc[clean.order_id == 3].iloc[0]
    assert o3["discount"] == 0.0 and o3["unit_price_azn"] == pytest.approx(100.0, abs=0.1)  # USD -> AZN
    assert np.isfinite(clean["total_amount_azn"]).all()
