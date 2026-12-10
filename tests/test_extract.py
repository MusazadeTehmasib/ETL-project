import json

import pytest

from src.etl.extract import ExtractError, extract_customers, extract_orders, extract_products, extract_rates


def test_extract_orders_csv(tmp_path):
    p = tmp_path / "o.csv"
    p.write_text("order_id,quantity\n1,2\n2,3\n")
    assert len(extract_orders(p)) == 2


def test_extract_customers_json(tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps([{"customer_id": 1}, {"customer_id": 2}]))
    assert len(extract_customers(p)) == 2


def test_extract_products_xml(tmp_path):
    p = tmp_path / "p.xml"
    p.write_text('<products><product id="7"><product_name>X</product_name><unit_price_azn>5</unit_price_azn></product></products>')
    df = extract_products(p)
    assert df.loc[0, "product_id"] == "7" and df.loc[0, "product_name"] == "X"


def test_missing_and_corrupt_files(tmp_path):
    with pytest.raises(ExtractError):
        extract_orders(tmp_path / "none.csv")
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    with pytest.raises(ExtractError):
        extract_customers(bad)
    badxml = tmp_path / "bad.xml"
    badxml.write_text("<a>")
    with pytest.raises(ExtractError):
        extract_products(badxml)


def test_rates_fallback_when_api_down(monkeypatch):
    import requests
    def boom(*a, **k):
        raise requests.ConnectionError("offline")
    monkeypatch.setattr(requests, "get", boom)
    rates = extract_rates()
    assert set(rates) == {"AZN", "USD", "EUR"} and rates["AZN"] == 1.0
