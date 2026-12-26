
import duckdb

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

con.execute("""
    CREATE OR REPLACE VIEW customer_rfm AS
    SELECT *
    FROM read_parquet('data/processed/customer_rfm.parquet')
""")


# 1. Highest frequency customers

print("\nTOP 20 CUSTOMERS BY FREQUENCY")

frequency_outliers = con.execute("""
    SELECT
        user_id,
        frequency,
        monetary,
        purchase_events,
        missing_session_events,
        recency

    FROM customer_rfm

    ORDER BY frequency DESC

    LIMIT 20
""").df()

print(frequency_outliers.to_string(index=False))


# 2. Highest monetary customers

print("\nTOP 20 CUSTOMERS BY MONETARY VALUE")

monetary_outliers = con.execute("""
    SELECT
        user_id,
        frequency,
        monetary,
        purchase_events,
        missing_session_events,
        recency

    FROM customer_rfm

    ORDER BY monetary DESC

    LIMIT 20
""").df()

print(monetary_outliers.to_string(index=False))


# 3. Compare extreme customers with purchase events

print("\nPURCHASE EVENT DETAILS FOR TOP MONETARY CUSTOMERS")

purchase_details = con.execute("""
    WITH top_customers AS (

        SELECT user_id

        FROM customer_rfm

        ORDER BY monetary DESC

        LIMIT 10

    )

    SELECT
        p.user_id,

        COUNT(*) AS purchase_events,

        COUNT(DISTINCT p.user_session) AS purchase_sessions,

        ROUND(SUM(p.price), 2) AS total_value,

        ROUND(AVG(p.price), 2) AS average_event_price,

        MIN(p.price) AS minimum_event_price,

        MAX(p.price) AS maximum_event_price

    FROM read_parquet('data/processed/20*.parquet') p

    INNER JOIN top_customers t
        ON p.user_id = t.user_id

    WHERE p.event_type = 'purchase'

    GROUP BY p.user_id

    ORDER BY total_value DESC
""").df()

print(purchase_details.to_string(index=False))

con.close()
