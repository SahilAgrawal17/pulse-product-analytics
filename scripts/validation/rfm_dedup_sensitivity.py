
import duckdb

con = duckdb.connect()
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

query = """
WITH raw_events AS (
    SELECT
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

deduplicated_events AS (
    SELECT DISTINCT *
    FROM raw_events
),

raw_rfm AS (
    SELECT
        user_id,
        MAX(event_time)::DATE AS last_purchase_date,
        COUNT(DISTINCT user_session) AS frequency,
        SUM(price) AS monetary,
        COUNT(*) AS purchase_events
    FROM raw_events
    GROUP BY user_id
),

deduplicated_rfm AS (
    SELECT
        user_id,
        MAX(event_time)::DATE AS last_purchase_date,
        COUNT(DISTINCT user_session) AS frequency,
        SUM(price) AS monetary,
        COUNT(*) AS purchase_events
    FROM deduplicated_events
    GROUP BY user_id
),

comparison AS (
    SELECT
        r.user_id,
        r.last_purchase_date AS raw_last_purchase,
        d.last_purchase_date AS dedup_last_purchase,
        r.frequency AS raw_frequency,
        d.frequency AS dedup_frequency,
        r.monetary AS raw_monetary,
        d.monetary AS dedup_monetary,
        r.purchase_events AS raw_events,
        d.purchase_events AS dedup_events
    FROM raw_rfm r
    INNER JOIN deduplicated_rfm d USING (user_id)
)

SELECT
    COUNT(*) AS customers,

    SUM(raw_events) AS raw_purchase_events,
    SUM(dedup_events) AS dedup_purchase_events,
    SUM(raw_events - dedup_events) AS removed_candidate_rows,

    COUNT(*) FILTER (
        WHERE raw_monetary != dedup_monetary
    ) AS customers_with_monetary_change,

    ROUND(SUM(raw_monetary), 2) AS raw_total_monetary,
    ROUND(SUM(dedup_monetary), 2) AS dedup_total_monetary,

    ROUND(
        SUM(raw_monetary - dedup_monetary), 2
    ) AS monetary_difference,

    ROUND(
        100.0 * SUM(raw_monetary - dedup_monetary)
        / NULLIF(SUM(raw_monetary), 0),
        3
    ) AS monetary_difference_pct,

    COUNT(*) FILTER (
        WHERE raw_frequency != dedup_frequency
    ) AS customers_with_frequency_change,

    COUNT(*) FILTER (
        WHERE raw_last_purchase != dedup_last_purchase
    ) AS customers_with_recency_change

FROM comparison
"""

result = con.execute(query).df()

print("\nRAW VS DEDUPLICATED RFM")
print(result.to_string(index=False))

con.close()
