
import duckdb

con = duckdb.connect()
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

query = """
CREATE OR REPLACE TABLE rfm_monthly_snapshots AS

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

months AS (
    SELECT DISTINCT
        DATE_TRUNC('month', event_time)::DATE AS snapshot_month
    FROM purchase_events
),

customer_rfm AS (
    SELECT
        m.snapshot_month,
        p.user_id,

        DATE_DIFF(
            'day',
            MAX(p.event_time)::DATE,
            (m.snapshot_month + INTERVAL '1 month' - INTERVAL '1 day')::DATE
        ) AS recency,

        COUNT(DISTINCT p.user_session) AS frequency,
        SUM(p.price) AS monetary

    FROM months m
    JOIN purchase_events p
        ON p.event_time < m.snapshot_month + INTERVAL '1 month'

    GROUP BY
        m.snapshot_month,
        p.user_id
),

thresholds AS (
    SELECT
        snapshot_month,

        QUANTILE_CONT(recency, 0.2) AS r20,
        QUANTILE_CONT(recency, 0.4) AS r40,
        QUANTILE_CONT(recency, 0.6) AS r60,
        QUANTILE_CONT(recency, 0.8) AS r80,

        QUANTILE_CONT(monetary, 0.2) AS m20,
        QUANTILE_CONT(monetary, 0.4) AS m40,
        QUANTILE_CONT(monetary, 0.6) AS m60,
        QUANTILE_CONT(monetary, 0.8) AS m80

    FROM customer_rfm
    GROUP BY snapshot_month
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

    FROM customer_rfm r
    JOIN thresholds t USING (snapshot_month)
)

SELECT
    *,

    CASE
        WHEN f_score IS NULL THEN 'Data review'

        WHEN r_score >= 4
             AND f_score >= 4
             AND m_score >= 4
            THEN 'Champions'

        WHEN r_score >= 3
             AND f_score >= 4
            THEN 'Loyal customers'

        WHEN r_score >= 4
             AND m_score = 5
            THEN 'Recent high-value'

        WHEN r_score >= 4
             AND f_score = 3
            THEN 'Potential loyal'

        WHEN r_score >= 4
             AND f_score <= 2
            THEN 'Recent one-time / occasional'

        WHEN r_score <= 2
             AND m_score >= 4
            THEN 'At-risk high-value'

        WHEN r_score <= 2
             AND f_score >= 3
            THEN 'At-risk repeat'

        WHEN r_score = 1
             AND f_score <= 2
            THEN 'Hibernating'

        WHEN r_score = 2
             AND f_score <= 2
            THEN 'Cooling off'

        ELSE 'Mid-recency occasional'
    END AS customer_segment

FROM scored;
"""

con.execute(query)

# --------------------------------------------------
# 1. SEGMENT DISTRIBUTION
# --------------------------------------------------

print("\nMONTHLY CUSTOMER SEGMENT DISTRIBUTION")

print(con.execute("""
SELECT
    snapshot_month,
    customer_segment,
    COUNT(*) AS customers,
    ROUND(
        COUNT(*) * 100.0 /
        SUM(COUNT(*)) OVER (PARTITION BY snapshot_month),
        2
    ) AS customer_pct
FROM rfm_monthly_snapshots
GROUP BY 1, 2
ORDER BY 1, 3 DESC;
""").df().to_string(index=False))

# --------------------------------------------------
# 2. SEGMENT PERFORMANCE
# --------------------------------------------------

print("\nMONTHLY SEGMENT PERFORMANCE")

print(con.execute("""
SELECT
    snapshot_month,
    customer_segment,
    COUNT(*) AS customers,
    ROUND(AVG(recency), 1) AS avg_recency,
    ROUND(AVG(frequency), 2) AS avg_frequency,
    ROUND(AVG(monetary), 2) AS avg_monetary,
    ROUND(SUM(monetary), 2) AS total_monetary,

    ROUND(
        SUM(monetary) * 100.0 /
        SUM(SUM(monetary)) OVER (PARTITION BY snapshot_month),
        2
    ) AS monetary_contribution_pct

FROM rfm_monthly_snapshots
GROUP BY 1, 2
ORDER BY 1, 3 DESC;
""").df().to_string(index=False))

# --------------------------------------------------
# 3. VALIDATION
# --------------------------------------------------

print("\nVALIDATION")

print(con.execute("""
SELECT
    snapshot_month,
    COUNT(*) AS customer_records,
    COUNT(DISTINCT user_id) AS unique_customers,

    COUNT(*) FILTER (
        WHERE recency < 0
           OR frequency < 1
           OR monetary <= 0
           OR r_score NOT BETWEEN 1 AND 5
           OR m_score NOT BETWEEN 1 AND 5
    ) AS invalid_records

FROM rfm_monthly_snapshots
GROUP BY snapshot_month
ORDER BY snapshot_month;
""").df().to_string(index=False))

# --------------------------------------------------
# 4. SAVE SNAPSHOTS
# --------------------------------------------------

con.execute("""
    COPY rfm_monthly_snapshots
    TO 'data/processed/rfm_monthly_snapshots.parquet'
    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

print("\nSaved: data/processed/rfm_monthly_snapshots.parquet")

con.close()
