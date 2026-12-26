
import duckdb

con = duckdb.connect()
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

query = """
CREATE OR REPLACE TABLE customer_rfm_scored AS

WITH purchase_events AS (
    SELECT DISTINCT
        user_id, user_session, event_time,
        product_id, price, category_code, brand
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
),

thresholds AS (
    SELECT
        QUANTILE_CONT(recency, 0.2) AS r20,
        QUANTILE_CONT(recency, 0.4) AS r40,
        QUANTILE_CONT(recency, 0.6) AS r60,
        QUANTILE_CONT(recency, 0.8) AS r80,
        QUANTILE_CONT(monetary, 0.2) AS m20,
        QUANTILE_CONT(monetary, 0.4) AS m40,
        QUANTILE_CONT(monetary, 0.6) AS m60,
        QUANTILE_CONT(monetary, 0.8) AS m80
    FROM rfm
)

SELECT
    r.*,

    CASE
        WHEN recency <= r20 THEN 5
        WHEN recency <= r40 THEN 4
        WHEN recency <= r60 THEN 3
        WHEN recency <= r80 THEN 2
        ELSE 1
    END AS r_score,

    CASE
        WHEN frequency = 1 THEN 1
        WHEN frequency = 2 THEN 2
        WHEN frequency BETWEEN 3 AND 4 THEN 3
        WHEN frequency BETWEEN 5 AND 9 THEN 4
        WHEN frequency >= 10 THEN 5
        ELSE NULL
    END AS f_score,

    CASE
        WHEN monetary <= m20 THEN 1
        WHEN monetary <= m40 THEN 2
        WHEN monetary <= m60 THEN 3
        WHEN monetary <= m80 THEN 4
        ELSE 5
    END AS m_score

FROM rfm r
CROSS JOIN thresholds;
"""

con.execute(query)

print("\nMONETARY SCORE DISTRIBUTION")

print(con.execute("""
SELECT
    m_score,
    COUNT(*) AS customers,
    ROUND(AVG(monetary), 2) AS avg_monetary
FROM customer_rfm_scored
GROUP BY m_score
ORDER BY m_score
""").df().to_string(index=False))

print("\nCOMBINED RFM SCORE DISTRIBUTION")

print(con.execute("""
SELECT
    r_score,
    f_score,
    m_score,
    COUNT(*) AS customers
FROM customer_rfm_scored
GROUP BY 1, 2, 3
ORDER BY 1 DESC, 2 DESC, 3 DESC
""").df().to_string(index=False))

print("\nVALIDATION")

print(con.execute("""
SELECT
    COUNT(*) AS customers,
    COUNT(DISTINCT user_id) AS unique_customers,
    COUNT(*) FILTER (
        WHERE r_score NOT BETWEEN 1 AND 5
        OR m_score NOT BETWEEN 1 AND 5
        OR f_score NOT BETWEEN 1 AND 5
    ) AS invalid_scores
FROM customer_rfm_scored
""").df().to_string(index=False))

con.close()
