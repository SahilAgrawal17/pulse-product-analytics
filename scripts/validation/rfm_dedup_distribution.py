
import duckdb

con = duckdb.connect()
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

query = """
WITH raw_events AS (
    SELECT
        user_id, user_session, event_time,
        product_id, price, category_code, brand
    FROM read_parquet('data/processed/20*.parquet')
    WHERE event_type = 'purchase'
),

deduplicated_events AS (
    SELECT DISTINCT *
    FROM raw_events
),

raw_rfm AS (
    SELECT user_id, SUM(price) AS monetary
    FROM raw_events
    GROUP BY user_id
),

deduplicated_rfm AS (
    SELECT user_id, SUM(price) AS monetary
    FROM deduplicated_events
    GROUP BY user_id
),

combined AS (
    SELECT
        r.user_id,
        r.monetary AS raw_monetary,
        d.monetary AS dedup_monetary
    FROM raw_rfm r
    JOIN deduplicated_rfm d USING (user_id)
),

percentiles AS (
    SELECT
        'Raw' AS dataset,
        COUNT(*) AS customers,
        QUANTILE_CONT(raw_monetary, 0.50) AS p50,
        QUANTILE_CONT(raw_monetary, 0.75) AS p75,
        QUANTILE_CONT(raw_monetary, 0.90) AS p90,
        QUANTILE_CONT(raw_monetary, 0.95) AS p95,
        QUANTILE_CONT(raw_monetary, 0.99) AS p99,
        MAX(raw_monetary) AS maximum
    FROM combined

    UNION ALL

    SELECT
        'Deduplicated',
        COUNT(*),
        QUANTILE_CONT(dedup_monetary, 0.50),
        QUANTILE_CONT(dedup_monetary, 0.75),
        QUANTILE_CONT(dedup_monetary, 0.90),
        QUANTILE_CONT(dedup_monetary, 0.95),
        QUANTILE_CONT(dedup_monetary, 0.99),
        MAX(dedup_monetary)
    FROM combined
)

SELECT * FROM percentiles
"""

print("\nMONETARY DISTRIBUTION")
print(con.execute(query).df().to_string(index=False))

con.close()
