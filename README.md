# Tam ETL Pipeline — Azərbaycan e-ticarət sifarişləri

Python (Extract) → Pandas/NumPy (Transform + Quality) → PostgreSQL (Load) → SQL sorğuları və qrafiklər.
Bütün sistem **Docker Compose** ilə bir əmrlə işə düşür.

## Mənbələr (3 fərqli format + 1 API)
| Mənbə | Format | Qeyd sayı (xam) |
|---|---|---|
| `data/raw/orders.csv` | CSV | 6 695 |
| `data/raw/customers.json` | JSON | 1 545 |
| `data/raw/products.xml` | XML | 112 |
| CBAR məzənnə API | XML (REST) | USD/EUR (əlçatmaz olarsa `rates_fallback.csv`) |

**Cəmi: 8 352 xam qeyd (tələb: ≥ 5 000).**
> Diqqət: dataset `src/etl/generate_data.py` ilə **simulyasiya** edilib (seed=42, təkrarlanandır) və qəsdən dublikat, boş, səhv formatlı dəyərlər ehtiva edir.

## Sürətli başlanğıc (Docker)
```bash
cp .env.example .env        # istəyə bağlı
docker compose up --build
```
Nəticə: `output/*.csv` (SQL nəticələri), `output/charts/*.png`, `logs/etl.log`.
Təkrar işə salma təhlükəsizdir (idempotent): `docker compose up` yenidən çalışdıqda 0 yeni sətir əlavə olunur.

Testlər: `docker compose run --rm etl pytest -q`
Bazaya baxmaq: `docker exec -it etl_postgres psql -U etl_user -d etl_db`

## Lokal işə salma (Docker-siz)
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export POSTGRES_HOST=localhost      # lokal PostgreSQL: istifadəçi etl_user / etl_pass / etl_db
python -m src.etl.pipeline && python -m src.etl.report
pytest -q
```

## Struktur
```
src/etl/  config, logger, generate_data, extract, transform, quality, load, pipeline, report
sql/      schema.sql (DDL), analytics.sql (8 analitik sorğu)
tests/    19 unit test (extract / transform / quality)
docs/     Yekun hesabat (docx)
```

## Pipeline axını
1. **Extract** — CSV/JSON/XML + CBAR API (timeout + fallback), `ExtractError`.
2. **Transform** — tarix formatlarının vahidləşdirilməsi, telefon/e-poçt/şəhər standartlaşdırılması, dublikatların silinməsi, valyuta → AZN (NumPy), anomal qiymət/endirim idarəsi, rədd edilənlərin səbəblə saxlanması.
3. **Quality** — 16 yoxlama (unikallıq, FK, aralıq, cəmin düzgünlüyü, tamlıq). Kritik xəta → yükləmə dayanır.
4. **Load** — vahid tranzaksiya, `ON CONFLICT DO NOTHING`, PK/FK/CHECK məhdudiyyətləri, post-load yoxlama.
5. **Log** — `logs/etl.log` (fayl + konsol), `etl_run_log` və `data_quality_results` cədvəlləri.
