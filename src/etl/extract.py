"""EXTRACT mərhələsi: CSV, JSON, XML və REST API (CBAR) mənbələrindən oxuma."""
import json
from xml.etree import ElementTree as ET

import pandas as pd
import requests

from .config import CBAR_URL, RAW_DIR
from .logger import get_logger

log = get_logger("etl.extract")


class ExtractError(Exception):
    pass


def extract_orders(path=None) -> pd.DataFrame:
    path = path or RAW_DIR / "orders.csv"
    try:
        df = pd.read_csv(path, dtype=str)  # hər şeyi str oxu, tipləri transform-da təyin et
    except FileNotFoundError as e:
        raise ExtractError(f"Orders faylı tapılmadı: {path}") from e
    log.info("Orders (CSV) oxundu: %d sətir", len(df))
    return df


def extract_customers(path=None) -> pd.DataFrame:
    path = path or RAW_DIR / "customers.json"
    try:
        with open(path, encoding="utf-8") as f:
            df = pd.DataFrame(json.load(f))
    except (FileNotFoundError, json.JSONDecodeError) as e:
        raise ExtractError(f"Customers JSON oxuna bilmədi: {path}") from e
    log.info("Customers (JSON) oxundu: %d sətir", len(df))
    return df


def extract_products(path=None) -> pd.DataFrame:
    path = path or RAW_DIR / "products.xml"
    try:
        root = ET.parse(path).getroot()
    except (FileNotFoundError, ET.ParseError) as e:
        raise ExtractError(f"Products XML oxuna bilmədi: {path}") from e
    rows = [{"product_id": p.get("id"), **{c.tag: c.text for c in p}} for p in root.findall("product")]
    df = pd.DataFrame(rows)
    log.info("Products (XML) oxundu: %d sətir", len(df))
    return df


def extract_rates(date: str | None = None, timeout: int = 8) -> dict[str, float]:
    """CBAR API-dən məzənnə; uğursuz olarsa ehtiyat fayla keçir."""
    date = date or pd.Timestamp.today().strftime("%d.%m.%Y")
    try:
        r = requests.get(CBAR_URL.format(date=date), timeout=timeout)
        r.raise_for_status()
        root = ET.fromstring(r.content)
        rates = {"AZN": 1.0}
        for v in root.iter("Valute"):
            code = v.get("Code")
            if code in ("USD", "EUR"):
                rates[code] = float(v.findtext("Value")) / float(v.findtext("Nominal") or 1)
        if len(rates) == 3:
            log.info("Məzənnələr CBAR API-dən alındı (%s): %s", date, rates)
            return rates
        raise ExtractError("CBAR cavabında USD/EUR tapılmadı")
    except (requests.RequestException, ET.ParseError, ExtractError, ValueError) as e:
        log.warning("CBAR API əlçatmazdır (%s) -> fallback fayl istifadə olunur", e)
        df = pd.read_csv(RAW_DIR / "rates_fallback.csv")
        return dict(zip(df["currency"], df["rate_to_azn"].astype(float)))


def extract_all() -> dict:
    data = {
        "orders": extract_orders(),
        "customers": extract_customers(),
        "products": extract_products(),
        "rates": extract_rates(),
    }
    total = sum(len(v) for k, v in data.items() if k != "rates")
    log.info("EXTRACT tamamlandı. Cəmi xam qeyd: %d", total)
    return data
