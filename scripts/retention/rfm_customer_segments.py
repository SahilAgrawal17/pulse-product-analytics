
import duckdb

con = duckdb.connect()
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

query = """
CREATE OR REPLACE TABLE customer_rfm_segmented AS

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
),

scored AS (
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
    CROSS JOIN thresholds
)

SELECT
    *,
    CASE
        WHEN f_score IS NULL THEN 'Data review'
        WHEN r_score >= 4 AND f_score >= 4 AND m_score >= 4
            THEN 'Champions'
        WHEN r_score >= 3 AND f_score >= 4
            THEN 'Loyal customers'
        WHEN r_score >= 4 AND m_score = 5
            THEN 'Recent high-value'
        WHEN r_score >= 4 AND f_score = 3
            THEN 'Potential loyal'
        WHEN r_score >= 4 AND f_score <= 2
            THEN 'Recent one-time / occasional'
        WHEN r_score <= 2 AND m_score >= 4
            THEN 'At-risk high-value'
        WHEN r_score <= 2 AND f_score >= 3
            THEN 'At-risk repeat'
        WHEN r_score = 1 AND f_score <= 2
            THEN 'Hibernating'
        WHEN r_score = 2 AND f_score <= 2
            THEN 'Cooling off'
        ELSE 'Other customers'
    END AS customer_segment

FROM scored;
"""

con.execute(query)

print("\nCUSTOMER SEGMENT SUMMARY")

summary_query = """
SELECT
    customer_segment,
    COUNT(*) AS customers,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2)
        AS customer_pct,
    ROUND(AVG(recency), 1) AS avg_recency,
    ROUND(AVG(frequency), 2) AS avg_frequency,
    ROUND(AVG(monetary), 2) AS avg_monetary,
    ROUND(SUM(monetary), 2) AS total_monetary,
    ROUND(
        SUM(monetary) * 100.0 / SUM(SUM(monetary)) OVER (),
        2
    ) AS monetary_contribution_pct
FROM customer_rfm_segmented
GROUP BY customer_segment
ORDER BY customers DESC;
"""

print(con.execute(summary_query).df().to_string(index=False))

print("\nSEGMENT VALIDATION")

print(con.execute("""
SELECT
    COUNT(*) AS total_customers,
    COUNT(DISTINCT user_id) AS unique_customers,
    COUNT(*) FILTER (
        WHERE customer_segment IS NULL
    ) AS missing_segments
FROM customer_rfm_segmented;
""").df().to_string(index=False))

con.close()
