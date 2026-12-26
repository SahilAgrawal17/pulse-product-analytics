
import duckdb

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

SNAPSHOT_FILE = "data/processed/rfm_monthly_snapshots.parquet"

MONTHLY_FILES = [
    "data/processed/2019-10.parquet",
    "data/processed/2019-11.parquet",
    "data/processed/2019-12.parquet",
    "data/processed/2020-01.parquet",
    "data/processed/2020-02.parquet",
    "data/processed/2020-03.parquet",
    "data/processed/2020-04.parquet",
]

OUTPUT_FILE = (
    "data/processed/rfm_potential_loyal_returner_profile.parquet"
)


# --------------------------------------------------
# 1. LOAD POTENTIAL LOYAL SNAPSHOT TRANSITIONS
# --------------------------------------------------

print("\nLoading Potential loyal transitions...")

con.execute(f"""
    CREATE OR REPLACE TABLE potential_loyal AS

    WITH ordered_snapshots AS (
        SELECT
            user_id,
            snapshot_month,
            customer_segment,

            LEAD(snapshot_month) OVER (
                PARTITION BY user_id
                ORDER BY snapshot_month
            ) AS next_month

        FROM read_parquet('{SNAPSHOT_FILE}')
    )

    SELECT
        user_id,
        snapshot_month,
        next_month,

        CAST(next_month AS TIMESTAMP)
            AS next_month_start,

        CAST(
            next_month + INTERVAL '1 month'
            AS TIMESTAMP
        ) AS next_month_end_exclusive

    FROM ordered_snapshots

    WHERE customer_segment = 'Potential loyal'
      AND next_month IS NOT NULL
      AND DATE_DIFF(
          'month',
          snapshot_month,
          next_month
      ) = 1
""")


# --------------------------------------------------
# 2. LOAD AND DEDUPLICATE PURCHASE EVENTS
# --------------------------------------------------

print("Loading purchase events...")

file_list = "[" + ", ".join(
    "'" + path + "'" for path in MONTHLY_FILES
) + "]"

con.execute(f"""
    CREATE OR REPLACE TABLE purchase_events AS

    SELECT DISTINCT
        user_id,
        user_session,
        event_time,
        product_id,
        category_code,
        brand,
        price

    FROM read_parquet({file_list})

    WHERE event_type = 'purchase'
""")


# --------------------------------------------------
# 3. IDENTIFY THE LAST PURCHASE SESSION
# --------------------------------------------------

print("Identifying previous purchase sessions...")

con.execute("""
    CREATE OR REPLACE TABLE previous_purchase_session AS

    SELECT
        p.user_id,
        p.snapshot_month,
        p.next_month,
        p.next_month_start,
        p.next_month_end_exclusive,

        e.event_time AS last_purchase_time,
        e.user_session AS previous_session

    FROM potential_loyal p

    LEFT JOIN purchase_events e
        ON p.user_id = e.user_id
       AND e.event_time < p.next_month_start

    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY
            p.user_id,
            p.snapshot_month

        ORDER BY
            e.event_time DESC NULLS LAST,
            e.user_session DESC NULLS LAST
    ) = 1
""")


# --------------------------------------------------
# 4. PROFILE THE PREVIOUS PURCHASE SESSION
# --------------------------------------------------

print("Profiling previous purchase sessions...")

con.execute("""
    CREATE OR REPLACE TABLE previous_session_profile AS

    SELECT
        p.user_id,
        p.snapshot_month,
        p.next_month,
        p.next_month_start,
        p.next_month_end_exclusive,

        p.last_purchase_time,
        p.previous_session,

        COUNT(e.event_time)
            AS previous_session_events,

        COUNT(DISTINCT e.product_id)
            AS previous_session_products,

        COUNT(DISTINCT e.category_code)
            AS previous_session_categories,

        COUNT(DISTINCT e.brand)
            AS previous_session_brands,

        SUM(e.price)
            AS previous_session_value

    FROM previous_purchase_session p

    LEFT JOIN purchase_events e
        ON p.user_id = e.user_id
       AND p.previous_session = e.user_session

    GROUP BY
        p.user_id,
        p.snapshot_month,
        p.next_month,
        p.next_month_start,
        p.next_month_end_exclusive,
        p.last_purchase_time,
        p.previous_session
""")


# --------------------------------------------------
# 5. CALCULATE CUMULATIVE PURCHASE HISTORY
# --------------------------------------------------

print("Calculating cumulative purchase history...")

con.execute("""
    CREATE OR REPLACE TABLE historical_purchase_profile AS

    SELECT
        p.user_id,
        p.snapshot_month,

        COUNT(DISTINCT e.user_session)
            AS previous_purchase_frequency,

        COUNT(*)
            AS previous_purchase_events,

        SUM(e.price)
            AS previous_cumulative_monetary,

        COUNT(DISTINCT e.product_id)
            AS historical_distinct_products,

        COUNT(DISTINCT e.category_code)
            AS historical_distinct_categories,

        COUNT(DISTINCT e.brand)
            AS historical_distinct_brands

    FROM potential_loyal p

    LEFT JOIN purchase_events e
        ON p.user_id = e.user_id
       AND e.event_time < p.next_month_start

    GROUP BY
        p.user_id,
        p.snapshot_month
""")


# --------------------------------------------------
# 6. IDENTIFY NEXT-MONTH PURCHASERS
# --------------------------------------------------

print("Identifying next-month purchasers...")

con.execute("""
    CREATE OR REPLACE TABLE next_month_activity AS

    SELECT
        p.user_id,
        p.snapshot_month,

        COUNT(DISTINCT e.user_session)
            AS next_month_purchase_sessions,

        SUM(e.price)
            AS next_month_purchase_value

    FROM potential_loyal p

    INNER JOIN purchase_events e
        ON p.user_id = e.user_id
       AND e.event_time >= p.next_month_start
       AND e.event_time < p.next_month_end_exclusive

    GROUP BY
        p.user_id,
        p.snapshot_month
""")


# --------------------------------------------------
# 7. BUILD CUSTOMER-LEVEL COMPARISON TABLE
# --------------------------------------------------

print("Building customer-level comparison table...")

con.execute("""
    CREATE OR REPLACE TABLE returner_profile AS

    SELECT
        p.user_id,
        p.snapshot_month,
        p.next_month,

        p.last_purchase_time,
        p.previous_session,

        CASE
            WHEN p.last_purchase_time IS NOT NULL
                THEN 1
            ELSE 0
        END AS has_previous_purchase,

        COALESCE(
            p.previous_session_events,
            0
        ) AS previous_session_events,

        COALESCE(
            p.previous_session_products,
            0
        ) AS previous_session_products,

        COALESCE(
            p.previous_session_categories,
            0
        ) AS previous_session_categories,

        COALESCE(
            p.previous_session_brands,
            0
        ) AS previous_session_brands,

        COALESCE(
            p.previous_session_value,
            0
        ) AS previous_session_value,

        COALESCE(
            h.previous_purchase_frequency,
            0
        ) AS previous_purchase_frequency,

        COALESCE(
            h.previous_purchase_events,
            0
        ) AS previous_purchase_events,

        COALESCE(
            h.previous_cumulative_monetary,
            0
        ) AS previous_cumulative_monetary,

        COALESCE(
            h.historical_distinct_products,
            0
        ) AS historical_distinct_products,

        COALESCE(
            h.historical_distinct_categories,
            0
        ) AS historical_distinct_categories,

        COALESCE(
            h.historical_distinct_brands,
            0
        ) AS historical_distinct_brands,

        CASE
            WHEN n.user_id IS NOT NULL THEN 1
            ELSE 0
        END AS purchased_next_month,

        COALESCE(
            n.next_month_purchase_sessions,
            0
        ) AS next_month_purchase_sessions,

        COALESCE(
            n.next_month_purchase_value,
            0
        ) AS next_month_purchase_value,

        CASE
            WHEN n.user_id IS NOT NULL
                THEN 'Returned'
            ELSE 'Did not return'
        END AS return_status

    FROM previous_session_profile p

    LEFT JOIN historical_purchase_profile h
        ON p.user_id = h.user_id
       AND p.snapshot_month = h.snapshot_month

    LEFT JOIN next_month_activity n
        ON p.user_id = n.user_id
       AND p.snapshot_month = n.snapshot_month
""")


# --------------------------------------------------
# 8. OVERALL RETURNER VS NON-RETURNER COMPARISON
# --------------------------------------------------

print("\nRETURNER VS NON-RETURNER PROFILE")

print(con.execute("""
    SELECT
        return_status,

        COUNT(*) AS customer_transitions,

        ROUND(
            COUNT(*) * 100.0 /
            SUM(COUNT(*)) OVER (),
            2
        ) AS customer_pct,

        ROUND(
            AVG(previous_purchase_frequency),
            2
        ) AS avg_purchase_frequency,

        QUANTILE_CONT(
            previous_purchase_frequency,
            0.50
        ) AS median_purchase_frequency,

        ROUND(
            AVG(previous_cumulative_monetary),
            2
        ) AS avg_cumulative_monetary,

        ROUND(
            QUANTILE_CONT(
                previous_cumulative_monetary,
                0.50
            ),
            2
        ) AS median_cumulative_monetary,

        ROUND(
            AVG(previous_session_value),
            2
        ) AS avg_previous_session_value,

        ROUND(
            QUANTILE_CONT(
                previous_session_value,
                0.50
            ),
            2
        ) AS median_previous_session_value,

        ROUND(
            AVG(previous_session_products),
            2
        ) AS avg_previous_session_products,

        ROUND(
            AVG(previous_session_categories),
            2
        ) AS avg_previous_session_categories,

        ROUND(
            AVG(previous_session_brands),
            2
        ) AS avg_previous_session_brands,

        ROUND(
            AVG(historical_distinct_products),
            2
        ) AS avg_historical_distinct_products,

        ROUND(
            AVG(historical_distinct_categories),
            2
        ) AS avg_historical_distinct_categories,

        ROUND(
            AVG(historical_distinct_brands),
            2
        ) AS avg_historical_distinct_brands

    FROM returner_profile

    GROUP BY return_status

    ORDER BY
        CASE return_status
            WHEN 'Returned' THEN 1
            ELSE 2
        END
""").df().to_string(index=False))


# --------------------------------------------------
# 9. PURCHASE FREQUENCY DISTRIBUTION
# --------------------------------------------------

print("\nPURCHASE FREQUENCY DISTRIBUTION")

print(con.execute("""
    WITH banded AS (
        SELECT
            *,

            CASE
                WHEN previous_purchase_frequency = 1
                    THEN '1 session'

                WHEN previous_purchase_frequency = 2
                    THEN '2 sessions'

                WHEN previous_purchase_frequency BETWEEN 3 AND 4
                    THEN '3-4 sessions'

                WHEN previous_purchase_frequency BETWEEN 5 AND 9
                    THEN '5-9 sessions'

                ELSE '10+ sessions'
            END AS frequency_band

        FROM returner_profile
    )

    SELECT
        frequency_band,
        return_status,

        COUNT(*) AS customer_transitions,

        ROUND(
            COUNT(*) * 100.0 /
            SUM(COUNT(*)) OVER (
                PARTITION BY frequency_band
            ),
            2
        ) AS pct_within_frequency_band

    FROM banded

    GROUP BY
        frequency_band,
        return_status

    ORDER BY
        CASE frequency_band
            WHEN '1 session' THEN 1
            WHEN '2 sessions' THEN 2
            WHEN '3-4 sessions' THEN 3
            WHEN '5-9 sessions' THEN 4
            ELSE 5
        END,
        return_status
""").df().to_string(index=False))


# --------------------------------------------------
# 10. RETURN RATE BY PURCHASE FREQUENCY
# --------------------------------------------------

print("\nNEXT-MONTH RETURN RATE BY PURCHASE FREQUENCY")

print(con.execute("""
    WITH banded AS (
        SELECT
            *,

            CASE
                WHEN previous_purchase_frequency = 1
                    THEN '1 session'

                WHEN previous_purchase_frequency = 2
                    THEN '2 sessions'

                WHEN previous_purchase_frequency BETWEEN 3 AND 4
                    THEN '3-4 sessions'

                WHEN previous_purchase_frequency BETWEEN 5 AND 9
                    THEN '5-9 sessions'

                ELSE '10+ sessions'
            END AS frequency_band

        FROM returner_profile
    )

    SELECT
        frequency_band,

        COUNT(*) AS customer_transitions,

        SUM(purchased_next_month)
            AS returning_customers,

        ROUND(
            AVG(purchased_next_month) * 100,
            2
        ) AS next_month_purchase_rate_pct

    FROM banded

    GROUP BY frequency_band

    ORDER BY
        CASE frequency_band
            WHEN '1 session' THEN 1
            WHEN '2 sessions' THEN 2
            WHEN '3-4 sessions' THEN 3
            WHEN '5-9 sessions' THEN 4
            ELSE 5
        END
""").df().to_string(index=False))


# --------------------------------------------------
# 11. RETURN RATE BY PREVIOUS SESSION PRODUCT COUNT
# --------------------------------------------------

print("\nNEXT-MONTH RETURN RATE BY PREVIOUS SESSION PRODUCT COUNT")

print(con.execute("""
    WITH banded AS (
        SELECT
            *,

            CASE
                WHEN previous_session_products = 1
                    THEN '1 product'

                WHEN previous_session_products = 2
                    THEN '2 products'

                WHEN previous_session_products BETWEEN 3 AND 4
                    THEN '3-4 products'

                WHEN previous_session_products BETWEEN 5 AND 9
                    THEN '5-9 products'

                ELSE '10+ products'
            END AS product_band

        FROM returner_profile
    )

    SELECT
        product_band,

        COUNT(*) AS customer_transitions,

        SUM(purchased_next_month)
            AS returning_customers,

        ROUND(
            AVG(purchased_next_month) * 100,
            2
        ) AS next_month_purchase_rate_pct

    FROM banded

    GROUP BY product_band

    ORDER BY
        CASE product_band
            WHEN '1 product' THEN 1
            WHEN '2 products' THEN 2
            WHEN '3-4 products' THEN 3
            WHEN '5-9 products' THEN 4
            ELSE 5
        END
""").df().to_string(index=False))


# --------------------------------------------------
# 12. RETURN RATE BY PREVIOUS SESSION VALUE QUINTILE
# --------------------------------------------------

print("\nNEXT-MONTH RETURN RATE BY PREVIOUS SESSION VALUE QUINTILE")

con.execute("""
    CREATE OR REPLACE TABLE session_value_bands AS

    SELECT
        *,

        NTILE(5) OVER (
            ORDER BY previous_session_value
        ) AS session_value_quintile

    FROM returner_profile
""")

print(con.execute("""
    SELECT
        session_value_quintile,

        COUNT(*) AS customer_transitions,

        SUM(purchased_next_month)
            AS returning_customers,

        ROUND(
            AVG(previous_session_value),
            2
        ) AS avg_previous_session_value,

        ROUND(
            AVG(purchased_next_month) * 100,
            2
        ) AS next_month_purchase_rate_pct

    FROM session_value_bands

    GROUP BY session_value_quintile

    ORDER BY session_value_quintile
""").df().to_string(index=False))


# --------------------------------------------------
# 13. RETURN RATE BY PREVIOUS SESSION CATEGORY DIVERSITY
# --------------------------------------------------

print("\nNEXT-MONTH RETURN RATE BY PREVIOUS SESSION CATEGORY DIVERSITY")

print(con.execute("""
    WITH banded AS (
        SELECT
            *,

            CASE
                WHEN previous_session_categories = 1
                    THEN '1 category'

                WHEN previous_session_categories = 2
                    THEN '2 categories'

                WHEN previous_session_categories BETWEEN 3 AND 4
                    THEN '3-4 categories'

                ELSE '5+ categories'
            END AS category_band

        FROM returner_profile
    )

    SELECT
        category_band,

        COUNT(*) AS customer_transitions,

        SUM(purchased_next_month)
            AS returning_customers,

        ROUND(
            AVG(purchased_next_month) * 100,
            2
        ) AS next_month_purchase_rate_pct

    FROM banded

    GROUP BY category_band

    ORDER BY
        CASE category_band
            WHEN '1 category' THEN 1
            WHEN '2 categories' THEN 2
            WHEN '3-4 categories' THEN 3
            ELSE 4
        END
""").df().to_string(index=False))


# --------------------------------------------------
# 14. RETURN RATE BY PREVIOUS SESSION BRAND DIVERSITY
# --------------------------------------------------

print("\nNEXT-MONTH RETURN RATE BY PREVIOUS SESSION BRAND DIVERSITY")

print(con.execute("""
    WITH banded AS (
        SELECT
            *,

            CASE
                WHEN previous_session_brands = 1
                    THEN '1 brand'

                WHEN previous_session_brands = 2
                    THEN '2 brands'

                WHEN previous_session_brands BETWEEN 3 AND 4
                    THEN '3-4 brands'

                ELSE '5+ brands'
            END AS brand_band

        FROM returner_profile
    )

    SELECT
        brand_band,

        COUNT(*) AS customer_transitions,

        SUM(purchased_next_month)
            AS returning_customers,

        ROUND(
            AVG(purchased_next_month) * 100,
            2
        ) AS next_month_purchase_rate_pct

    FROM banded

    GROUP BY brand_band

    ORDER BY
        CASE brand_band
            WHEN '1 brand' THEN 1
            WHEN '2 brands' THEN 2
            WHEN '3-4 brands' THEN 3
            ELSE 4
        END
""").df().to_string(index=False))


# --------------------------------------------------
# 15. MONTHLY RETURNER VS NON-RETURNER COMPARISON
# --------------------------------------------------

print("\nMONTHLY RETURNER VS NON-RETURNER COMPARISON")

print(con.execute("""
    SELECT
        snapshot_month,
        return_status,

        COUNT(*) AS customer_transitions,

        ROUND(
            AVG(previous_purchase_frequency),
            2
        ) AS avg_purchase_frequency,

        ROUND(
            AVG(previous_cumulative_monetary),
            2
        ) AS avg_cumulative_monetary,

        ROUND(
            AVG(previous_session_value),
            2
        ) AS avg_previous_session_value,

        ROUND(
            AVG(previous_session_products),
            2
        ) AS avg_previous_session_products,

        ROUND(
            AVG(previous_session_categories),
            2
        ) AS avg_previous_session_categories,

        ROUND(
            AVG(previous_session_brands),
            2
        ) AS avg_previous_session_brands

    FROM returner_profile

    GROUP BY
        snapshot_month,
        return_status

    ORDER BY
        snapshot_month,
        return_status
""").df().to_string(index=False))


# --------------------------------------------------
# 16. VALIDATION
# --------------------------------------------------

print("\nVALIDATION")

print(con.execute("""
    SELECT
        COUNT(*) AS total_transitions,

        COUNT(DISTINCT user_id)
            AS unique_customers,

        COUNT(*) FILTER (
            WHERE has_previous_purchase = 0
        ) AS missing_previous_purchase,

        COUNT(*) FILTER (
            WHERE previous_purchase_frequency = 0
        ) AS zero_historical_frequency,

        COUNT(*) FILTER (
            WHERE previous_session_value < 0
        ) AS negative_previous_session_value,

        COUNT(*) FILTER (
            WHERE previous_cumulative_monetary < 0
        ) AS negative_cumulative_monetary,

        COUNT(*) FILTER (
            WHERE purchased_next_month = 1
              AND next_month_purchase_sessions = 0
        ) AS invalid_return_purchase_details,

        COUNT(*) FILTER (
            WHERE purchased_next_month NOT IN (0, 1)
        ) AS invalid_return_flags

    FROM returner_profile
""").df().to_string(index=False))


# --------------------------------------------------
# 17. SAVE CUSTOMER-LEVEL RESULTS
# --------------------------------------------------

con.execute(f"""
    COPY returner_profile
    TO '{OUTPUT_FILE}'
    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

print(f"\nSaved: {OUTPUT_FILE}")

con.close()
