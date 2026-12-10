"""Analitik SQL sorğuları + qrafiklər. Nəticələr: output/*.csv və output/charts/*.png"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from .config import CHART_DIR, OUTPUT_DIR, SQL_DIR
from .load import get_engine
from .logger import get_logger

log = get_logger("etl.report")
plt.rcParams.update({"figure.dpi": 130, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.alpha": 0.3, "font.size": 10})


def load_queries() -> dict[str, str]:
    text = (SQL_DIR / "analytics.sql").read_text(encoding="utf-8")
    queries = {}
    for block in text.split("-- name:")[1:]:
        name, _, body = block.partition("\n")
        queries[name.strip()] = body.strip().rstrip(";")
    return queries


def run_queries(engine) -> dict[str, pd.DataFrame]:
    out = {}
    for name, sql in load_queries().items():
        out[name] = pd.read_sql(sql, engine)
        out[name].to_csv(OUTPUT_DIR / f"{name}.csv", index=False)
        log.info("SQL sorğusu '%s' -> %d sətir", name, len(out[name]))
    return out


def make_charts(r: dict[str, pd.DataFrame]) -> list[str]:
    CHART_DIR.mkdir(parents=True, exist_ok=True)
    files = []

    m = r["monthly_revenue"]
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.plot(pd.to_datetime(m["month"]), m["revenue_azn"].astype(float), marker="o", color="#1f6feb")
    ax.set(title="Aylıq gəlir (delivered + shipped)", xlabel="Ay", ylabel="Gəlir, AZN")
    fig.autofmt_xdate(); fig.tight_layout(); fig.savefig(CHART_DIR / "01_monthly_revenue.png"); plt.close(fig)
    files.append("01_monthly_revenue.png")

    c = r["category_revenue"]
    fig, ax = plt.subplots(figsize=(7, 4))
    bars = ax.bar(c["category"], c["revenue_azn"].astype(float), color="#2da44e")
    ax.bar_label(bars, labels=[f"{p}%" for p in c["share_pct"]], padding=2)
    ax.set(title="Kateqoriyalar üzrə gəlir və pay", ylabel="Gəlir, AZN")
    fig.tight_layout(); fig.savefig(CHART_DIR / "02_category_revenue.png"); plt.close(fig)
    files.append("02_category_revenue.png")

    ci = r["city_performance"].sort_values("revenue_azn")
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.barh(ci["city"], ci["revenue_azn"].astype(float), color="#bf8700")
    ax.set(title="Şəhərlər üzrə gəlir", xlabel="Gəlir, AZN")
    fig.tight_layout(); fig.savefig(CHART_DIR / "03_city_revenue.png"); plt.close(fig)
    files.append("03_city_revenue.png")

    sp = r["status_payment_matrix"].pivot(index="payment_method", columns="status", values="orders").fillna(0)
    ax = sp.plot(kind="bar", stacked=True, figsize=(8, 4.2), colormap="Set2")
    ax.set(title="Ödəniş üsulu və sifariş statusu", xlabel="", ylabel="Sifariş sayı")
    ax.legend(title="Status", loc="center left", bbox_to_anchor=(1.0, 0.5), frameon=False)
    plt.xticks(rotation=0); plt.tight_layout(); plt.savefig(CHART_DIR / "04_payment_status.png"); plt.close()
    files.append("04_payment_status.png")

    rj = r["rejected_summary"]
    fig, ax = plt.subplots(figsize=(8, 3.8))
    ax.barh(rj["reject_reason"][::-1], rj["rows"][::-1], color="#cf222e")
    ax.set(title="ETL: rədd edilmiş sətirlər (səbəb üzrə)", xlabel="Sətir sayı")
    fig.tight_layout(); fig.savefig(CHART_DIR / "05_rejected_rows.png"); plt.close(fig)
    files.append("05_rejected_rows.png")
    return files


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    engine = get_engine()
    results = run_queries(engine)
    files = make_charts(results)
    log.info("Qrafiklər hazırdır: %s", files)


if __name__ == "__main__":
    main()
