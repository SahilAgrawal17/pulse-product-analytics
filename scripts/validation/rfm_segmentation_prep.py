
import duckdb

con = duckdb.connect()
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

query = """
WITH purchase_events AS (
    SELECT DISTINCT
        user_id,
        user_session,
        event_time,
        product_id,
        price,
        category_code,
        brand
    FROM read_parquet('data/processed/20*.parquet')
    WHERE event_type = 'purchase'
),

customer_rfm AS (
    SELECT
        user_id,
        MAX(event_time)::DATE AS last_purchase_date,
        COUNT(DISTINCT user_session) AS frequency,
        SUM(price) AS monetary
    FROM purchase_events
    GROUP BY user_id
),

rfm AS (
    SELECT
        user_id,
        DATE_DIFF(
            'day',
            last_purchase_date,
            DATE '2020-04-30'
        ) AS recency,
        frequency,
        monetary
    FROM customer_rfm
)

SELECT
    'Recency' AS metric,
    COUNT(*) AS customers,
    MIN(recency) AS min_value,
    QUANTILE_CONT(recency, 0.25) AS p25,
    QUANTILE_CONT(recency, 0.50) AS p50,
    QUANTILE_CONT(recency, 0.75) AS p75,
    QUANTILE_CONT(recency, 0.90) AS p90
FROM rfm

UNION ALL

SELECT
    'Frequency',
    COUNT(*),
    MIN(frequency),
    QUANTILE_CONT(frequency, 0.25),
    QUANTILE_CONT(frequency, 0.50),
    QUANTILE_CONT(frequency, 0.75),
    QUANTILE_CONT(frequency, 0.90)
FROM rfm

UNION ALL

SELECT
    'Monetary',
    COUNT(*),
    MIN(monetary),
    QUANTILE_CONT(monetary, 0.25),
    QUANTILE_CONT(monetary, 0.50),
    QUANTILE_CONT(monetary, 0.75),
    QUANTILE_CONT(monetary, 0.90)
FROM rfm;

"""

print(con.execute(query).df().to_string(index=False))

print("\nFREQUENCY DISTRIBUTION")

frequency_query = """
WITH purchase_events AS (
    SELECT DISTINCT
        user_id, user_session, event_time,
        product_id, price, category_code, brand
    FROM read_parquet('data/processed/20*.parquet')
    WHERE event_type = 'purchase'
),
customer_frequency AS (
    SELECT
        user_id,
        COUNT(DISTINCT user_session) AS frequency
    FROM purchase_events
    GROUP BY user_id
)
SELECT
    frequency,
    COUNT(*) AS customers,
    ROUND(
        COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (),
        2
    ) AS customer_pct
FROM customer_frequency
GROUP BY frequency
ORDER BY frequency
LIMIT 20;
"""

print(con.execute(frequency_query).df().to_string(index=False))

con.close()
