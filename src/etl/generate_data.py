"""Müxtəlif formatlı (CSV, JSON, XML) xam mənbə məlumatlarının generasiyası.

Qeyd: real bazar məlumatı olmadığından, Azərbaycan e-ticarət ssenarisi üzrə
SİMULYASİYA olunmuş, qəsdən "çirkli" (dublikat, boş, səhv format) dataset yaradılır.
Seed sabitdir -> nəticələr təkrarlanandır.
"""
import json
import random
from xml.etree import ElementTree as ET

import numpy as np
import pandas as pd

from .config import RAW_DIR

SEED = 42
CITIES = ["Baku", "Ganja", "Sumqayit", "Mingachevir", "Lankaran", "Shirvan", "Sheki", "Nakhchivan"]
CITY_VARIANTS = {
    "Baku": ["Baku", "baku", "BAKU", "Bakı", "Baki", " Baku "],
    "Ganja": ["Ganja", "ganja", "Gəncə", "GANJA"],
    "Sumqayit": ["Sumqayit", "Sumgait", "sumqayıt", "SUMQAYIT"],
    "Mingachevir": ["Mingachevir", "Mingəçevir", "mingachevir"],
    "Lankaran": ["Lankaran", "Lənkəran", "lankaran"],
    "Shirvan": ["Shirvan", "Şirvan", "shirvan"],
    "Sheki": ["Sheki", "Şəki", "sheki"],
    "Nakhchivan": ["Nakhchivan", "Naxçıvan", "nakhchivan"],
}
FIRST = ["Elnur", "Aysel", "Rashad", "Leyla", "Tural", "Nigar", "Orxan", "Gunel", "Kamran", "Sevinj",
         "Farid", "Narmin", "Vusal", "Aytən", "Emil", "Sabina", "Ramil", "Lamiya", "Cavid", "Arzu"]
LAST = ["Mammadov", "Aliyev", "Hasanov", "Huseynov", "Guliyev", "Ismayilov", "Abbasov",
        "Rzayev", "Jafarov", "Karimov", "Najafov", "Safarov"]
CATEGORIES = {
    "Electronics": ["Phone", "Laptop", "Headphones", "Tablet", "Smartwatch", "Monitor"],
    "Home": ["Vacuum", "Blender", "Kettle", "Lamp", "Heater", "Iron"],
    "Clothing": ["Jacket", "Sneakers", "Jeans", "Shirt", "Coat", "Dress"],
    "Books": ["Novel", "Textbook", "Atlas", "Comics", "Dictionary"],
    "Sports": ["Football", "Dumbbells", "Yoga Mat", "Bike Helmet", "Tent"],
}
BRANDS = ["Azertex", "Bakutech", "Caspian", "Absheron", "Kura", "Gobustan"]
STATUSES = ["delivered", "shipped", "pending", "cancelled", "returned"]
PAYMENTS = ["card", "cash", "bank_transfer", "wallet"]


def _phone(rng: random.Random) -> str:
    prefix = rng.choice(["50", "51", "55", "70", "77", "99"])
    num = "".join(str(rng.randint(0, 9)) for _ in range(7))
    style = rng.randint(0, 3)
    if style == 0:
        return f"+994{prefix}{num}"
    if style == 1:
        return f"0{prefix} {num[:3]} {num[3:5]} {num[5:]}"
    if style == 2:
        return f"994-{prefix}-{num[:3]}-{num[3:]}"
    return f"({prefix}) {num}"


def generate_customers(n: int, rng: random.Random) -> pd.DataFrame:
    rows = []
    for i in range(1, n + 1):
        fn, ln = rng.choice(FIRST), rng.choice(LAST)
        city = rng.choice(CITIES)
        email = f"{fn}.{ln}{i}@example.az".lower().replace("ə", "e")
        name = f"{fn} {ln}"
        r = rng.random()
        if r < 0.05:
            name = name.upper()
        elif r < 0.10:
            name = f"  {name.lower()} "
        if rng.random() < 0.06:
            email = None
        elif rng.random() < 0.03:
            email = email.replace("@", "")  # yanlış email
        reg = pd.Timestamp("2021-01-01") + pd.Timedelta(days=rng.randint(0, 1400))
        rows.append({
            "customer_id": i,
            "full_name": name,
            "email": email.upper() if (email and rng.random() < 0.05) else email,
            "phone": _phone(rng) if rng.random() > 0.04 else None,
            "city": rng.choice(CITY_VARIANTS[city]),
            "registration_date": reg.strftime("%Y-%m-%d"),
            "segment": rng.choice(["Regular", "Premium", "VIP", None, "regular", "PREMIUM"]),
        })
    df = pd.DataFrame(rows)
    dups = df.sample(frac=0.03, random_state=SEED)  # dublikat müştərilər
    return pd.concat([df, dups], ignore_index=True)


def generate_products(rng: random.Random) -> list[dict]:
    products, pid = [], 1
    for cat, items in CATEGORIES.items():
        for item in items:
            for brand in rng.sample(BRANDS, 4):
                base = {"Electronics": 450, "Home": 90, "Clothing": 70, "Books": 18, "Sports": 55}[cat]
                price = round(base * rng.uniform(0.5, 2.2), 2)
                products.append({"product_id": pid, "product_name": f"{brand} {item}",
                                 "category": cat if rng.random() > 0.05 else cat.lower(),
                                 "brand": brand, "unit_price_azn": price})
                pid += 1
    return products


def generate_orders(n: int, n_customers: int, products: list[dict], rng: random.Random,
                    np_rng: np.random.Generator) -> pd.DataFrame:
    pids = [p["product_id"] for p in products]
    price_of = {p["product_id"]: p["unit_price_azn"] for p in products}
    fx = {"AZN": 1.0, "USD": 1.70, "EUR": 1.95}
    # Populyar məhsullar daha çox satılır (qeyri-bərabər paylanma)
    weights = np_rng.dirichlet(np.ones(len(pids)) * 0.6)
    chosen = np_rng.choice(pids, size=n, p=weights)
    start = pd.Timestamp("2024-01-01")
    rows = []
    for i in range(n):
        d = start + pd.Timedelta(days=int(np_rng.integers(0, 730)))
        fmt = rng.choice(["%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%Y/%m/%d"])
        status = rng.choices(STATUSES, weights=[60, 15, 10, 10, 5])[0]
        if rng.random() < 0.15:
            status = status.upper() if rng.random() < 0.5 else status.capitalize()
        cur = rng.choices(["AZN", "USD", "EUR"], weights=[85, 10, 5])[0]
        qty = int(np_rng.choice([1, 1, 1, 2, 2, 3, 4, 5]))
        rows.append({
            "order_id": 100000 + i,
            "customer_id": int(np_rng.integers(1, n_customers + 1)),
            "product_id": int(chosen[i]),
            "quantity": qty,
            "order_date": d.strftime(fmt),
            "status": status,
            "payment_method": rng.choice(PAYMENTS + [None]),
            "discount": round(rng.choice([0, 0, 0, 0.05, 0.1, 0.15, 0.2]), 2),
            "currency": cur,
            "unit_price": round(price_of[int(chosen[i])] / fx[cur], 2),  # sifariş valyutasında
        })
    df = pd.DataFrame(rows)
    # Qəsdən keyfiyyət problemləri
    idx = df.sample(frac=0.02, random_state=1).index
    df.loc[idx, "quantity"] = np_rng.choice([0, -1, -3], size=len(idx))           # yanlış say
    df.loc[df.sample(frac=0.015, random_state=2).index, "quantity"] = np.nan      # boş say
    df.loc[df.sample(frac=0.01, random_state=3).index, "discount"] = 0.95         # anomal endirim
    df.loc[df.sample(frac=0.01, random_state=4).index, "customer_id"] = 99999     # yetim FK
    df.loc[df.sample(frac=0.01, random_state=5).index, "order_date"] = "not a date"
    df.loc[df.sample(frac=0.005, random_state=8).index, "unit_price"] *= 100          # qiymət outlier
    dups = df.sample(frac=0.03, random_state=6)                                    # dublikatlar
    return pd.concat([df, dups], ignore_index=True).sample(frac=1, random_state=7).reset_index(drop=True)


def write_products_xml(products: list[dict], path) -> None:
    root = ET.Element("products")
    for p in products:
        el = ET.SubElement(root, "product", id=str(p["product_id"]))
        for k in ("product_name", "category", "brand", "unit_price_azn"):
            ET.SubElement(el, k).text = str(p[k])
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def main(n_orders: int = 6500, n_customers: int = 1500) -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    rng, np_rng = random.Random(SEED), np.random.default_rng(SEED)
    customers = generate_customers(n_customers, rng)
    products = generate_products(rng)
    orders = generate_orders(n_orders, n_customers, products, rng, np_rng)

    orders.to_csv(RAW_DIR / "orders.csv", index=False)
    with open(RAW_DIR / "customers.json", "w", encoding="utf-8") as f:
        json.dump(customers.to_dict(orient="records"), f, ensure_ascii=False, indent=1)
    write_products_xml(products, RAW_DIR / "products.xml")
    # CBAR əlçatmaz olduqda istifadə olunan ehtiyat (fallback) məzənnə faylı
    pd.DataFrame({"currency": ["AZN", "USD", "EUR"], "rate_to_azn": [1.0, 1.70, 1.95]}) \
        .to_csv(RAW_DIR / "rates_fallback.csv", index=False)
    print(f"orders={len(orders)} customers={len(customers)} products={len(products)} "
          f"total={len(orders) + len(customers) + len(products)}")


if __name__ == "__main__":
    main()
