-- name: monthly_revenue
-- Aylıq gəlir, sifariş sayı və əvvəlki aya nisbətən artım (LAG pəncərə funksiyası)
WITH m AS (
    SELECT date_trunc('month', order_date)::date AS month,
           COUNT(*)                              AS orders,
           ROUND(SUM(total_amount_azn), 2)       AS revenue_azn
    FROM fact_orders
    WHERE status IN ('delivered', 'shipped')
    GROUP BY 1
)
SELECT month, orders, revenue_azn,
       ROUND(100.0 * (revenue_azn - LAG(revenue_azn) OVER (ORDER BY month))
             / NULLIF(LAG(revenue_azn) OVER (ORDER BY month), 0), 1) AS mom_growth_pct
FROM m
ORDER BY month;

-- name: category_revenue
-- Kateqoriyalar üzrə gəlir və ümumi gəlirdə pay
SELECT p.category,
       COUNT(*)                                   AS orders,
       SUM(o.quantity)                            AS units,
       ROUND(SUM(o.total_amount_azn), 2)          AS revenue_azn,
       ROUND(100.0 * SUM(o.total_amount_azn) / SUM(SUM(o.total_amount_azn)) OVER (), 1) AS share_pct
FROM fact_orders o
JOIN dim_products p USING (product_id)
WHERE o.status IN ('delivered', 'shipped')
GROUP BY p.category
ORDER BY revenue_azn DESC;

-- name: city_performance
-- Şəhərlər üzrə gəlir, orta çek və reytinq
SELECT c.city,
       COUNT(DISTINCT c.customer_id)              AS customers,
       COUNT(*)                                   AS orders,
       ROUND(SUM(o.total_amount_azn), 2)          AS revenue_azn,
       ROUND(AVG(o.total_amount_azn), 2)          AS avg_order_value_azn,
       RANK() OVER (ORDER BY SUM(o.total_amount_azn) DESC) AS revenue_rank
FROM fact_orders o
JOIN dim_customers c USING (customer_id)
WHERE o.status IN ('delivered', 'shipped')
GROUP BY c.city
ORDER BY revenue_rank;

-- name: top_customers
-- Ən çox xərcləyən 10 müştəri (CTE + RANK)
WITH spend AS (
    SELECT c.customer_id, c.full_name, c.city, c.segment,
           COUNT(*) AS orders,
           SUM(o.total_amount_azn) AS total_spent
    FROM fact_orders o
    JOIN dim_customers c USING (customer_id)
    WHERE o.status IN ('delivered', 'shipped')
    GROUP BY c.customer_id, c.full_name, c.city, c.segment
)
SELECT RANK() OVER (ORDER BY total_spent DESC) AS rank,
       customer_id, full_name, city, segment, orders, ROUND(total_spent, 2) AS total_spent_azn
FROM spend
ORDER BY rank
LIMIT 10;

-- name: segment_comparison
-- Müştəri seqmentləri üzrə müqayisəli təhlil
SELECT c.segment,
       COUNT(DISTINCT c.customer_id)                AS customers,
       COUNT(*)                                     AS orders,
       ROUND(SUM(o.total_amount_azn), 2)            AS revenue_azn,
       ROUND(AVG(o.total_amount_azn), 2)            AS avg_order_value_azn,
       ROUND(SUM(o.total_amount_azn) / COUNT(DISTINCT c.customer_id), 2) AS revenue_per_customer_azn
FROM fact_orders o
JOIN dim_customers c USING (customer_id)
WHERE o.status IN ('delivered', 'shipped')
GROUP BY c.segment
ORDER BY revenue_per_customer_azn DESC;

-- name: status_payment_matrix
-- Sifariş statusu və ödəniş üsulu üzrə say
SELECT payment_method, status, COUNT(*) AS orders
FROM fact_orders
GROUP BY payment_method, status
ORDER BY payment_method, status;

-- name: cancellation_rate_by_category
-- Kateqoriyalar üzrə ləğv/qaytarma faizi
SELECT p.category,
       COUNT(*) AS orders,
       ROUND(100.0 * COUNT(*) FILTER (WHERE o.status IN ('cancelled','returned')) / COUNT(*), 1) AS cancel_return_pct
FROM fact_orders o
JOIN dim_products p USING (product_id)
GROUP BY p.category
ORDER BY cancel_return_pct DESC;

-- name: rejected_summary
-- ETL zamanı rədd edilmiş sətirlərin səbəblər üzrə sayı (son run)
SELECT reject_reason, COUNT(*) AS rows
FROM rejected_orders
WHERE run_id = (SELECT MAX(run_id) FROM rejected_orders)
GROUP BY reject_reason
ORDER BY rows DESC;
