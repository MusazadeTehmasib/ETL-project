"""TRANSFORM mərhələsi: təmizləmə, standartlaşdırma, zənginləşdirmə (Pandas + NumPy)."""
import re

import numpy as np
import pandas as pd

from .logger import get_logger

log = get_logger("etl.transform")

EMAIL_RE = re.compile(r"^[a-z0-9._%+\-]+@[a-z0-9.\-]+\.[a-z]{2,}$")
DATE_FORMATS = ["%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%Y/%m/%d"]
VALID_STATUS = {"delivered", "shipped", "pending", "cancelled", "returned"}
VALID_PAYMENT = {"card", "cash", "bank_transfer", "wallet"}

CITY_MAP = {
    "baku": "Baku", "baki": "Baku", "bakı": "Baku",
    "ganja": "Ganja", "gəncə": "Ganja",
    "sumqayit": "Sumqayit", "sumgait": "Sumqayit", "sumqayıt": "Sumqayit",
    "mingachevir": "Mingachevir", "mingəçevir": "Mingachevir",
    "lankaran": "Lankaran", "lənkəran": "Lankaran",
    "shirvan": "Shirvan", "şirvan": "Shirvan",
    "sheki": "Sheki", "şəki": "Sheki",
    "nakhchivan": "Nakhchivan", "naxçıvan": "Nakhchivan",
}


def parse_mixed_dates(s: pd.Series) -> pd.Series:
    """Qarışıq formatlı tarixləri ardıcıl format sınaqları ilə parse edir (səhvlər -> NaT)."""
    out = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
    s = s.astype("string").str.strip()
    for fmt in DATE_FORMATS:
        mask = out.isna()
        if not mask.any():
            break
        out.loc[mask] = pd.to_datetime(s[mask], format=fmt, errors="coerce")
    return out


def normalize_phone(s: pd.Series) -> pd.Series:
    """Müxtəlif telefon formatlarını +994XXXXXXXXX formatına gətirir; yanlışlar -> NaN."""
    digits = s.astype("string").str.replace(r"\D", "", regex=True)
    digits = digits.str.replace(r"^(994)", "", regex=True).str.replace(r"^0", "", regex=True)
    valid = digits.str.len().eq(9).fillna(False)
    return pd.Series(np.where(valid, "+994" + digits.fillna(""), None), index=s.index, dtype="object")


def transform_customers(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    stats = {"input": len(df)}
    df = df.copy()
    df["customer_id"] = pd.to_numeric(df["customer_id"], errors="coerce")
    df = df.dropna(subset=["customer_id"])
    df["customer_id"] = df["customer_id"].astype(int)

    before = len(df)
    df = df.drop_duplicates(subset="customer_id", keep="first")
    stats["duplicates_removed"] = before - len(df)

    df["full_name"] = df["full_name"].astype("string").str.strip().str.replace(r"\s+", " ", regex=True).str.title()
    df["email"] = df["email"].astype("string").str.strip().str.lower()
    bad_email = ~df["email"].fillna("").str.match(EMAIL_RE)
    stats["invalid_or_missing_email"] = int(bad_email.sum())
    df.loc[bad_email, "email"] = pd.NA
    df["phone"] = normalize_phone(df["phone"])
    df["city"] = df["city"].astype("string").str.strip().str.lower().map(CITY_MAP).fillna("Other")
    df["registration_date"] = parse_mixed_dates(df["registration_date"])
    df["segment"] = df["segment"].astype("string").str.strip().str.title().replace({"Vip": "VIP"}).fillna("Unknown")

    # e-poçt unikal olmalıdır (eyni e-poçtlu sonrakı qeydlərdə e-poçt boşaldılır)
    dup_email = df["email"].notna() & df.duplicated("email", keep="first")
    df.loc[dup_email, "email"] = pd.NA
    stats["output"] = len(df)
    cols = ["customer_id", "full_name", "email", "phone", "city", "registration_date", "segment"]
    log.info("Customers transform: %s", stats)
    return df[cols].reset_index(drop=True), stats


def transform_products(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    stats = {"input": len(df)}
    df = df.copy()
    df["product_id"] = pd.to_numeric(df["product_id"], errors="coerce")
    df["unit_price_azn"] = pd.to_numeric(df["unit_price_azn"], errors="coerce")
    df = df.dropna(subset=["product_id", "unit_price_azn"])
    df = df[df["unit_price_azn"] > 0]
    df["product_id"] = df["product_id"].astype(int)
    df = df.drop_duplicates("product_id")
    df["category"] = df["category"].str.strip().str.title()
    df["product_name"] = df["product_name"].str.strip()
    df["brand"] = df["brand"].str.strip()
    stats["output"] = len(df)
    log.info("Products transform: %s", stats)
    return df[["product_id", "product_name", "category", "brand", "unit_price_azn"]].reset_index(drop=True), stats


def transform_orders(orders: pd.DataFrame, customers: pd.DataFrame, products: pd.DataFrame,
                     rates: dict[str, float]) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Qaytarır: (təmiz sifarişlər, rədd edilmiş sətirlər, statistika)."""
    stats = {"input": len(orders)}
    df = orders.copy()
    df["order_id_raw"] = df["order_id"]  # rədd edilənlərdə orijinal ID saxlanılır
    df["reject_reason"] = pd.Series(pd.NA, index=df.index, dtype="object")

    def flag(mask, reason):
        m = mask & df["reject_reason"].isna()
        df.loc[m, "reject_reason"] = reason
        stats[f"rejected_{reason}"] = int(m.sum())

    # 1) dublikatlar
    dup = df.duplicated(subset="order_id", keep="first")
    flag(dup, "duplicate_order_id")

    # 2) tip çevirmələri
    df["order_id"] = pd.to_numeric(df["order_id"], errors="coerce")
    df["customer_id"] = pd.to_numeric(df["customer_id"], errors="coerce")
    df["product_id"] = pd.to_numeric(df["product_id"], errors="coerce")
    df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce")
    df["discount"] = pd.to_numeric(df["discount"], errors="coerce")
    df["unit_price"] = pd.to_numeric(df["unit_price"], errors="coerce")
    df["order_date"] = parse_mixed_dates(df["order_date"])

    # 3) standartlaşdırma
    df["status"] = df["status"].astype("string").str.strip().str.lower()
    df["payment_method"] = df["payment_method"].astype("string").str.strip().str.lower().fillna("unknown")
    df["currency"] = df["currency"].astype("string").str.strip().str.upper()

    # 4) etibarsız sətirlər
    flag(df["order_date"].isna(), "invalid_date")
    flag(df["quantity"].isna() | (df["quantity"] <= 0), "invalid_quantity")
    flag(~df["status"].isin(VALID_STATUS), "invalid_status")
    flag(~df["currency"].isin(rates.keys()), "unknown_currency")
    flag(~df["customer_id"].isin(customers["customer_id"]), "orphan_customer")
    flag(~df["product_id"].isin(products["product_id"]), "orphan_product")

    # 5) anomal endirim -> 0 (sətir saxlanılır, düzəliş sayılır)
    bad_disc = df["discount"].isna() | (df["discount"] < 0) | (df["discount"] > 0.5)
    stats["discount_corrected"] = int(bad_disc.sum())
    df["discount"] = np.where(bad_disc, 0.0, df["discount"])

    # 6) AZN-ə konvertasiya (NumPy vektor əməliyyatı)
    rate = df["currency"].map(rates).astype(float)
    df["unit_price_azn"] = np.round(df["unit_price"] * rate, 2)

    # 7) qiymət outlier-i: kataloq qiyməti ilə nisbət
    catalog = df["product_id"].map(products.set_index("product_id")["unit_price_azn"])
    ratio = df["unit_price_azn"] / catalog
    flag(~ratio.between(0.2, 5.0), "price_outlier")

    rejects = df[df["reject_reason"].notna()].copy()
    rejects["order_id"] = rejects["order_id_raw"]
    clean = df[df["reject_reason"].isna()].copy()
    clean["total_amount_azn"] = np.round(clean["quantity"] * clean["unit_price_azn"] * (1 - clean["discount"]), 2)
    for c in ("order_id", "customer_id", "product_id", "quantity"):
        clean[c] = clean[c].astype(int)
    clean["order_date"] = clean["order_date"].dt.date
    cols = ["order_id", "customer_id", "product_id", "order_date", "quantity", "unit_price_azn",
            "discount", "total_amount_azn", "status", "payment_method", "currency"]
    stats["output"] = len(clean)
    stats["rejected_total"] = len(rejects)
    log.info("Orders transform: %s", stats)
    return clean[cols].reset_index(drop=True), rejects.reset_index(drop=True), stats


def transform_all(raw: dict) -> dict:
    customers, s_c = transform_customers(raw["customers"])
    products, s_p = transform_products(raw["products"])
    orders, rejects, s_o = transform_orders(raw["orders"], customers, products, raw["rates"])
    log.info("TRANSFORM tamamlandı: orders=%d customers=%d products=%d rejects=%d",
             len(orders), len(customers), len(products), len(rejects))
    return {"customers": customers, "products": products, "orders": orders, "rejects": rejects,
            "stats": {"customers": s_c, "products": s_p, "orders": s_o}}
