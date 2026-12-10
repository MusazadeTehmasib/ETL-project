-- Ulduz (star) sxemi: 2 ölçü (dimension) + 1 fakt cədvəli + ETL idarəetmə cədvəlləri
CREATE TABLE IF NOT EXISTS dim_customers (
    customer_id       INTEGER PRIMARY KEY,
    full_name         VARCHAR(120) NOT NULL,
    email             VARCHAR(160) UNIQUE,
    phone             VARCHAR(20),
    city              VARCHAR(40)  NOT NULL,
    registration_date DATE,
    segment           VARCHAR(20)  NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_products (
    product_id     INTEGER PRIMARY KEY,
    product_name   VARCHAR(120) NOT NULL,
    category       VARCHAR(40)  NOT NULL,
    brand          VARCHAR(40),
    unit_price_azn NUMERIC(12,2) NOT NULL CHECK (unit_price_azn > 0)
);

CREATE TABLE IF NOT EXISTS fact_orders (
    order_id         INTEGER PRIMARY KEY,                       -- dublikatların qarşısı (idempotent yükləmə)
    customer_id      INTEGER NOT NULL REFERENCES dim_customers(customer_id),
    product_id       INTEGER NOT NULL REFERENCES dim_products(product_id),
    order_date       DATE    NOT NULL,
    quantity         INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_azn   NUMERIC(12,2) NOT NULL CHECK (unit_price_azn > 0),
    discount         NUMERIC(4,2)  NOT NULL CHECK (discount BETWEEN 0 AND 0.5),
    total_amount_azn NUMERIC(14,2) NOT NULL CHECK (total_amount_azn >= 0),
    status           VARCHAR(20) NOT NULL
                     CHECK (status IN ('delivered','shipped','pending','cancelled','returned')),
    payment_method   VARCHAR(20) NOT NULL,
    currency         CHAR(3)     NOT NULL,
    loaded_at        TIMESTAMP   NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_orders_date     ON fact_orders(order_date);
CREATE INDEX IF NOT EXISTS idx_orders_customer ON fact_orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_orders_product  ON fact_orders(product_id);

CREATE TABLE IF NOT EXISTS etl_run_log (
    run_id         SERIAL PRIMARY KEY,
    started_at     TIMESTAMP NOT NULL DEFAULT NOW(),
    finished_at    TIMESTAMP,
    status         VARCHAR(12) NOT NULL DEFAULT 'RUNNING',
    rows_extracted INTEGER,
    rows_loaded    INTEGER,
    rows_rejected  INTEGER,
    message        TEXT
);

CREATE TABLE IF NOT EXISTS data_quality_results (
    id          SERIAL PRIMARY KEY,
    run_id      INTEGER REFERENCES etl_run_log(run_id),
    check_name  VARCHAR(80) NOT NULL,
    table_name  VARCHAR(40) NOT NULL,
    severity    VARCHAR(10) NOT NULL,
    passed      BOOLEAN NOT NULL,
    failed_rows INTEGER NOT NULL DEFAULT 0,
    details     TEXT
);

CREATE TABLE IF NOT EXISTS rejected_orders (
    run_id        INTEGER REFERENCES etl_run_log(run_id),
    order_id      VARCHAR(20),
    reject_reason VARCHAR(40) NOT NULL
);
