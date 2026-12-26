
import duckdb

con = duckdb.connect()
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

# --------------------------------------------------
# 1. Prepare deduplicated purchase events
# --------------------------------------------------

con.execute("""
CREATE OR REPLACE TEMP TABLE dedup_purchase_events AS
SELECT DISTINCT
    user_id,
    user_session,
    event_time,
    product_id,
    price,
    category_code,
    brand
FROM read_parquet('data/processed/20*.parquet')
WHERE event_type = 'purchase';
""")

# --------------------------------------------------
# 2. Recreate RFM scores and customer segments
# --------------------------------------------------

con.execute("""
CREATE OR REPLACE TEMP TABLE customer_segments AS

WITH customer_rfm AS (
    SELECT
        user_id,
        MAX(event_time)::DATE AS last_purchase_date,
        COUNT(DISTINCT user_session) AS frequency,
        SUM(price) AS monetary
    FROM dedup_purchase_events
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
        ELSE 'Mid-recency occasional'
    END AS customer_segment

FROM scored;
""")

# --------------------------------------------------
# 3. Calculate monthly performance by segment
# --------------------------------------------------

con.execute("""
CREATE OR REPLACE TABLE rfm_segment_monthly AS

WITH segment_sizes AS (
    SELECT
        customer_segment,
        COUNT(*) AS segment_customers
    FROM customer_segments
    GROUP BY customer_segment
),

months AS (
    SELECT DISTINCT
        DATE_TRUNC('month', event_time)::DATE AS purchase_month
    FROM dedup_purchase_events
),

monthly_activity AS (
    SELECT
        DATE_TRUNC('month', p.event_time)::DATE AS purchase_month,
        s.customer_segment,

        COUNT(DISTINCT p.user_id) AS purchasing_customers,

        COUNT(*) AS purchase_events,

        COUNT(DISTINCT (p.user_id, p.user_session))
            AS purchase_sessions,

        SUM(p.price) AS observed_monetary

    FROM dedup_purchase_events p
    JOIN customer_segments s
        ON p.user_id = s.user_id

    GROUP BY 1, 2
)

SELECT
    m.purchase_month,
    ss.customer_segment,
    ss.segment_customers,

    COALESCE(a.purchasing_customers, 0)
        AS purchasing_customers,

    ROUND(
        COALESCE(a.purchasing_customers, 0) * 100.0
        / ss.segment_customers,
        2
    ) AS monthly_purchase_participation_pct,

    COALESCE(a.purchase_events, 0) AS purchase_events,

    COALESCE(a.purchase_sessions, 0) AS purchase_sessions,

    ROUND(COALESCE(a.observed_monetary, 0), 2)
        AS observed_monetary,

    ROUND(
        COALESCE(a.observed_monetary, 0)
        / NULLIF(a.purchasing_customers, 0),
        2
    ) AS avg_monetary_per_purchaser

FROM months m
CROSS JOIN segment_sizes ss
LEFT JOIN monthly_activity a
    ON m.purchase_month = a.purchase_month
    AND ss.customer_segment = a.customer_segment;
""")

# --------------------------------------------------
# 4. Output monthly segment performance
# --------------------------------------------------

print("\nMONTHLY SEGMENT PERFORMANCE")

print(con.execute("""
SELECT *
FROM rfm_segment_monthly
ORDER BY purchase_month, segment_customers DESC;
""").df().to_string(index=False))

# --------------------------------------------------
# 5. Output segment-level summary
# --------------------------------------------------

print("\nSEGMENT MONTHLY SUMMARY")

print(con.execute("""
SELECT
    customer_segment,
    MAX(segment_customers) AS segment_customers,
    ROUND(AVG(monthly_purchase_participation_pct), 2)
        AS avg_monthly_participation_pct,
    ROUND(AVG(purchasing_customers), 0)
        AS avg_monthly_purchasers,
    SUM(purchase_sessions) AS total_purchase_sessions,
    SUM(purchase_events) AS total_purchase_events,
    ROUND(SUM(observed_monetary), 2) AS total_observed_monetary
FROM rfm_segment_monthly
GROUP BY customer_segment
ORDER BY total_observed_monetary DESC;
""").df().to_string(index=False))

# --------------------------------------------------
# 6. Validation
# --------------------------------------------------

print("\nVALIDATION")

print(con.execute("""
SELECT
    COUNT(*) AS monthly_records,
    COUNT(DISTINCT customer_segment) AS segments,
    COUNT(DISTINCT purchase_month) AS months,
    COUNT(*) FILTER (
        WHERE purchasing_customers > segment_customers
    ) AS invalid_customer_counts
FROM rfm_segment_monthly;
""").df().to_string(index=False))

con.close()
