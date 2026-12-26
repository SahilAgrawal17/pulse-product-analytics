
import duckdb

# --------------------------------------------------
# 1. CONNECT TO DUCKDB
# --------------------------------------------------

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")


# --------------------------------------------------
# 2. CALCULATE CUSTOMER-LEVEL RFM METRICS
# --------------------------------------------------

query = """
CREATE OR REPLACE TABLE customer_rfm AS

WITH purchase_events AS (

    SELECT
        user_id,
        user_session,
        event_time,
        price

    FROM read_parquet('data/processed/20*.parquet')

    WHERE event_type = 'purchase'

),

customer_metrics AS (

    SELECT
        user_id,

        -- Most recent purchase date
        MAX(event_time)::DATE AS last_purchase_date,

        -- Distinct purchase sessions
        COUNT(DISTINCT user_session) AS frequency,

        -- Total observed purchase-event value
        ROUND(SUM(price), 2) AS monetary,

        -- Additional data-quality information
        COUNT(*) AS purchase_events,

        COUNT(*) FILTER (
            WHERE user_session IS NULL
        ) AS missing_session_events

    FROM purchase_events

    GROUP BY user_id

)

SELECT
    user_id,

    last_purchase_date,

    -- Days since last purchase as of dataset snapshot date
    DATE_DIFF(
        'day',
        last_purchase_date,
        DATE '2020-04-30'
    ) AS recency,

    frequency,

    monetary,

    purchase_events,

    missing_session_events

FROM customer_metrics;
"""

con.execute(query)


# --------------------------------------------------
# 3. CUSTOMER RFM SUMMARY
# --------------------------------------------------

print("\nCUSTOMER RFM SUMMARY")

summary = con.execute("""
    SELECT
        COUNT(*) AS purchasing_customers,

        ROUND(AVG(recency), 2) AS avg_recency,

        ROUND(AVG(frequency), 2) AS avg_frequency,

        ROUND(AVG(monetary), 2) AS avg_monetary,

        MIN(recency) AS min_recency,
        MAX(recency) AS max_recency,

        MIN(frequency) AS min_frequency,
        MAX(frequency) AS max_frequency,

        MIN(monetary) AS min_monetary,
        MAX(monetary) AS max_monetary

    FROM customer_rfm
""").df()

print(summary.to_string(index=False))


# --------------------------------------------------
# 4. RFM DISTRIBUTIONS
# --------------------------------------------------

print("\nRFM DISTRIBUTIONS")

distributions = con.execute("""
    SELECT
        COUNT(*) AS customers,

        ROUND(AVG(recency), 2) AS avg_recency,
        MEDIAN(recency) AS median_recency,

        ROUND(AVG(frequency), 2) AS avg_frequency,
        MEDIAN(frequency) AS median_frequency,

        ROUND(AVG(monetary), 2) AS avg_monetary,
        MEDIAN(monetary) AS median_monetary

    FROM customer_rfm
""").df()

print(distributions.to_string(index=False))


# --------------------------------------------------
# 5. RFM VALIDATION
# --------------------------------------------------

print("\nRFM VALIDATION")

validation = con.execute("""
    SELECT
        COUNT(*) AS total_customers,

        COUNT(DISTINCT user_id) AS unique_customers,

        COUNT(*) FILTER (
            WHERE recency < 0
        ) AS invalid_recency,

        COUNT(*) FILTER (
            WHERE frequency < 0
        ) AS invalid_frequency,

        COUNT(*) FILTER (
            WHERE frequency = 0
        ) AS zero_frequency_customers,

        COUNT(*) FILTER (
            WHERE monetary <= 0
        ) AS invalid_monetary,

        COUNT(*) FILTER (
            WHERE recency IS NULL
               OR frequency IS NULL
               OR monetary IS NULL
        ) AS missing_rfm_values,

        COUNT(*) FILTER (
            WHERE missing_session_events > 0
        ) AS customers_with_missing_sessions,

        SUM(missing_session_events) AS total_missing_session_events

    FROM customer_rfm
""").df()

print(validation.to_string(index=False))


# --------------------------------------------------
# 6. INVESTIGATE ZERO-FREQUENCY CUSTOMERS
# --------------------------------------------------

print("\nZERO-FREQUENCY CUSTOMER CHECK")

zero_frequency = con.execute("""
    SELECT
        user_id,
        purchase_events,
        missing_session_events,
        last_purchase_date,
        monetary

    FROM customer_rfm

    WHERE frequency = 0

    LIMIT 20
""").df()

if len(zero_frequency) > 0:
    print(zero_frequency.to_string(index=False))
else:
    print("No zero-frequency customers found.")


# --------------------------------------------------
# 7. SAVE CUSTOMER-LEVEL RFM DATA
# --------------------------------------------------

con.execute("""
    COPY customer_rfm
    TO 'data/processed/customer_rfm.parquet'
    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

print("\nSaved: data/processed/customer_rfm.parquet")


# --------------------------------------------------
# 8. CLOSE CONNECTION
# --------------------------------------------------

con.close()
