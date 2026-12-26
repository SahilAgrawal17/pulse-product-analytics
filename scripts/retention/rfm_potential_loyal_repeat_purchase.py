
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

OUTPUT_FILE = "data/processed/rfm_potential_loyal_repeat_purchase.parquet"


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
# 3. IDENTIFY LAST PURCHASE BEFORE NEXT MONTH
#
# The previous snapshot month is considered complete
# through its final day.
#
# Therefore, the previous purchase history boundary
# is exclusive midnight on the first day of next_month.
# --------------------------------------------------

print("Finding previous purchase sessions...")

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
            e.user_session DESC NULLS LAST,
            e.product_id DESC NULLS LAST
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

        COUNT(DISTINCT e.product_id)
            AS previous_product_count,

        COUNT(DISTINCT e.category_code)
            AS previous_category_count,

        COUNT(DISTINCT e.brand)
            AS previous_brand_count,

        LIST(DISTINCT e.product_id)
            FILTER (
                WHERE e.product_id IS NOT NULL
            ) AS previous_products,

        LIST(DISTINCT e.category_code)
            FILTER (
                WHERE e.category_code IS NOT NULL
            ) AS previous_categories,

        LIST(DISTINCT e.brand)
            FILTER (
                WHERE e.brand IS NOT NULL
            ) AS previous_brands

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
# 5. AGGREGATE NEXT-MONTH PURCHASES
#
# Correct date window:
# >= first day of next month at 00:00
# < first day of the following month at 00:00
#
# This includes the entire final day of next_month.
# --------------------------------------------------

print("Aggregating next-month purchases...")

con.execute("""
    CREATE OR REPLACE TABLE next_month_purchases AS

    SELECT
        p.user_id,
        p.snapshot_month,

        MIN(e.event_time)
            AS first_next_purchase_time,

        COUNT(DISTINCT e.user_session)
            AS next_month_purchase_sessions,

        COUNT(*)
            AS next_month_purchase_events,

        SUM(e.price)
            AS next_month_purchase_value,

        COUNT(DISTINCT e.product_id)
            AS next_month_distinct_products,

        COUNT(DISTINCT e.category_code)
            AS next_month_distinct_categories,

        COUNT(DISTINCT e.brand)
            AS next_month_distinct_brands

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
# 6. IDENTIFY PRODUCT, CATEGORY AND BRAND OVERLAP
#
# Compare all next-month purchases against the
# customer's immediately preceding purchase session.
# --------------------------------------------------

print("Calculating product, category and brand overlap...")

con.execute("""
    CREATE OR REPLACE TABLE next_month_overlap AS

    SELECT
        p.user_id,
        p.snapshot_month,

        COUNT(DISTINCT e.product_id)
            AS next_products_in_previous_session,

        COUNT(DISTINCT e.category_code)
            AS next_categories_in_previous_session,

        COUNT(DISTINCT e.brand)
            AS next_brands_in_previous_session,

        COUNT(DISTINCT e.product_id)
            FILTER (
                WHERE list_contains(
                    p.previous_products,
                    e.product_id
                )
            ) AS same_products,

        COUNT(DISTINCT e.category_code)
            FILTER (
                WHERE list_contains(
                    p.previous_categories,
                    e.category_code
                )
            ) AS same_categories,

        COUNT(DISTINCT e.brand)
            FILTER (
                WHERE list_contains(
                    p.previous_brands,
                    e.brand
                )
            ) AS same_brands

    FROM previous_session_profile p

    INNER JOIN purchase_events e
        ON p.user_id = e.user_id
       AND e.event_time >= p.next_month_start
       AND e.event_time < p.next_month_end_exclusive

    GROUP BY
        p.user_id,
        p.snapshot_month
""")


# --------------------------------------------------
# 7. CREATE CUSTOMER-LEVEL ANALYSIS TABLE
# --------------------------------------------------

print("Building customer-level analysis...")

con.execute("""
    CREATE OR REPLACE TABLE repeat_purchase_analysis AS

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

        n.first_next_purchase_time,

        CASE
            WHEN n.user_id IS NOT NULL THEN 1
            ELSE 0
        END AS purchased_next_month,

        CASE
            WHEN p.last_purchase_time IS NOT NULL
             AND n.first_next_purchase_time IS NOT NULL

            THEN DATE_DIFF(
                'day',
                p.last_purchase_time,
                n.first_next_purchase_time
            )

            ELSE NULL
        END AS days_to_next_purchase,

        COALESCE(
            n.next_month_purchase_sessions,
            0
        ) AS next_month_purchase_sessions,

        COALESCE(
            n.next_month_purchase_events,
            0
        ) AS next_month_purchase_events,

        COALESCE(
            n.next_month_purchase_value,
            0
        ) AS next_month_purchase_value,

        COALESCE(
            n.next_month_distinct_products,
            0
        ) AS next_month_distinct_products,

        COALESCE(
            n.next_month_distinct_categories,
            0
        ) AS next_month_distinct_categories,

        COALESCE(
            n.next_month_distinct_brands,
            0
        ) AS next_month_distinct_brands,

        COALESCE(o.same_products, 0)
            AS same_products,

        COALESCE(o.same_categories, 0)
            AS same_categories,

        COALESCE(o.same_brands, 0)
            AS same_brands,

        CASE
            WHEN n.user_id IS NULL
                THEN 'No purchase'

            WHEN p.last_purchase_time IS NULL
                THEN 'Previous purchase unavailable'

            WHEN COALESCE(o.same_products, 0) > 0
                THEN 'Purchased same product'

            ELSE 'Purchased different products'
        END AS product_repeat_type,

        CASE
            WHEN n.user_id IS NULL
                THEN 'No purchase'

            WHEN p.last_purchase_time IS NULL
                THEN 'Previous purchase unavailable'

            WHEN COALESCE(o.same_categories, 0) > 0
                THEN 'Purchased same category'

            ELSE 'Purchased different categories'
        END AS category_repeat_type,

        CASE
            WHEN n.user_id IS NULL
                THEN 'No purchase'

            WHEN p.last_purchase_time IS NULL
                THEN 'Previous purchase unavailable'

            WHEN COALESCE(o.same_brands, 0) > 0
                THEN 'Purchased same brand'

            ELSE 'Purchased different brands'
        END AS brand_repeat_type

    FROM previous_session_profile p

    LEFT JOIN next_month_purchases n
        ON p.user_id = n.user_id
       AND p.snapshot_month = n.snapshot_month

    LEFT JOIN next_month_overlap o
        ON p.user_id = o.user_id
       AND p.snapshot_month = o.snapshot_month
""")


# --------------------------------------------------
# 8. OVERALL TIME TO NEXT PURCHASE
#
# Time calculations only include customers with
# both a previous purchase and a next-month purchase.
# --------------------------------------------------

print("\nTIME TO NEXT PURCHASE")

print(con.execute("""
    SELECT
        COUNT(*) AS starting_customers,

        COUNT(*) FILTER (
            WHERE purchased_next_month = 1
        ) AS customers_who_returned,

        COUNT(days_to_next_purchase)
            AS customers_with_valid_intervals,

        ROUND(
            AVG(days_to_next_purchase),
            2
        ) AS avg_days_to_next_purchase,

        QUANTILE_CONT(
            days_to_next_purchase,
            0.25
        ) AS p25_days,

        QUANTILE_CONT(
            days_to_next_purchase,
            0.50
        ) AS median_days,

        QUANTILE_CONT(
            days_to_next_purchase,
            0.75
        ) AS p75_days,

        QUANTILE_CONT(
            days_to_next_purchase,
            0.90
        ) AS p90_days

    FROM repeat_purchase_analysis
""").df().to_string(index=False))


# --------------------------------------------------
# 9. TIME TO NEXT PURCHASE DISTRIBUTION
#
# Percentages are calculated only among customers
# with valid previous and next purchase timestamps.
# --------------------------------------------------

print("\nTIME TO NEXT PURCHASE DISTRIBUTION")

print(con.execute("""
    SELECT
        CASE
            WHEN days_to_next_purchase <= 7
                THEN '0-7 days'

            WHEN days_to_next_purchase <= 14
                THEN '8-14 days'

            WHEN days_to_next_purchase <= 30
                THEN '15-30 days'

            WHEN days_to_next_purchase <= 60
                THEN '31-60 days'

            ELSE '61+ days'
        END AS purchase_interval,

        COUNT(*) AS customers,

        ROUND(
            COUNT(*) * 100.0 /
            SUM(COUNT(*)) OVER (),
            2
        ) AS customer_pct

    FROM repeat_purchase_analysis

    WHERE days_to_next_purchase IS NOT NULL

    GROUP BY purchase_interval

    ORDER BY
        CASE purchase_interval
            WHEN '0-7 days' THEN 1
            WHEN '8-14 days' THEN 2
            WHEN '15-30 days' THEN 3
            WHEN '31-60 days' THEN 4
            ELSE 5
        END
""").df().to_string(index=False))


# --------------------------------------------------
# 10. PRODUCT, CATEGORY AND BRAND REPEAT BEHAVIOUR
#
# Only customers with valid previous purchase
# sessions and next-month purchases are included.
# --------------------------------------------------

print("\nPRODUCT, CATEGORY AND BRAND REPEAT BEHAVIOUR")

print(con.execute("""
    SELECT
        COUNT(*) AS returning_customers,

        ROUND(
            AVG(
                CASE WHEN same_products > 0
                    THEN 1.0 ELSE 0.0 END
            ) * 100,
            2
        ) AS same_product_repeat_pct,

        ROUND(
            AVG(
                CASE WHEN same_categories > 0
                    THEN 1.0 ELSE 0.0 END
            ) * 100,
            2
        ) AS same_category_repeat_pct,

        ROUND(
            AVG(
                CASE WHEN same_brands > 0
                    THEN 1.0 ELSE 0.0 END
            ) * 100,
            2
        ) AS same_brand_repeat_pct,

        ROUND(
            AVG(next_month_distinct_products),
            2
        ) AS avg_distinct_products,

        ROUND(
            AVG(next_month_distinct_categories),
            2
        ) AS avg_distinct_categories,

        ROUND(
            AVG(next_month_distinct_brands),
            2
        ) AS avg_distinct_brands

    FROM repeat_purchase_analysis

    WHERE purchased_next_month = 1
      AND has_previous_purchase = 1
""").df().to_string(index=False))


# --------------------------------------------------
# 11. PRODUCT REPEAT DISTRIBUTION
# --------------------------------------------------

print("\nPRODUCT REPEAT DISTRIBUTION")

print(con.execute("""
    SELECT
        product_repeat_type,

        COUNT(*) AS customers,

        ROUND(
            COUNT(*) * 100.0 /
            SUM(COUNT(*)) OVER (),
            2
        ) AS customer_pct

    FROM repeat_purchase_analysis

    GROUP BY product_repeat_type

    ORDER BY customers DESC
""").df().to_string(index=False))


# --------------------------------------------------
# 12. CATEGORY REPEAT DISTRIBUTION
# --------------------------------------------------

print("\nCATEGORY REPEAT DISTRIBUTION")

print(con.execute("""
    SELECT
        category_repeat_type,

        COUNT(*) AS customers,

        ROUND(
            COUNT(*) * 100.0 /
            SUM(COUNT(*)) OVER (),
            2
        ) AS customer_pct

    FROM repeat_purchase_analysis

    GROUP BY category_repeat_type

    ORDER BY customers DESC
""").df().to_string(index=False))


# --------------------------------------------------
# 13. BRAND REPEAT DISTRIBUTION
# --------------------------------------------------

print("\nBRAND REPEAT DISTRIBUTION")

print(con.execute("""
    SELECT
        brand_repeat_type,

        COUNT(*) AS customers,

        ROUND(
            COUNT(*) * 100.0 /
            SUM(COUNT(*)) OVER (),
            2
        ) AS customer_pct

    FROM repeat_purchase_analysis

    GROUP BY brand_repeat_type

    ORDER BY customers DESC
""").df().to_string(index=False))


# --------------------------------------------------
# 14. MONTHLY PURCHASE INTERVAL AND REPEAT BEHAVIOUR
# --------------------------------------------------

print("\nMONTHLY REPEAT PURCHASE BEHAVIOUR")

print(con.execute("""
    SELECT
        snapshot_month,
        next_month,

        COUNT(*) AS starting_customers,

        COUNT(*) FILTER (
            WHERE purchased_next_month = 1
        ) AS returning_customers,

        ROUND(
            AVG(purchased_next_month) * 100,
            2
        ) AS next_month_purchase_rate_pct,

        COUNT(days_to_next_purchase)
            AS customers_with_valid_intervals,

        ROUND(
            AVG(days_to_next_purchase),
            2
        ) AS avg_days_to_next_purchase,

        ROUND(
            AVG(
                CASE WHEN same_products > 0
                    THEN 1.0 ELSE 0.0 END
            ) FILTER (
                WHERE purchased_next_month = 1
                  AND has_previous_purchase = 1
            ) * 100,
            2
        ) AS same_product_repeat_pct,

        ROUND(
            AVG(
                CASE WHEN same_categories > 0
                    THEN 1.0 ELSE 0.0 END
            ) FILTER (
                WHERE purchased_next_month = 1
                  AND has_previous_purchase = 1
            ) * 100,
            2
        ) AS same_category_repeat_pct,

        ROUND(
            AVG(
                CASE WHEN same_brands > 0
                    THEN 1.0 ELSE 0.0 END
            ) FILTER (
                WHERE purchased_next_month = 1
                  AND has_previous_purchase = 1
            ) * 100,
            2
        ) AS same_brand_repeat_pct

    FROM repeat_purchase_analysis

    GROUP BY
        snapshot_month,
        next_month

    ORDER BY snapshot_month
""").df().to_string(index=False))


# --------------------------------------------------
# 15. VALIDATION
# --------------------------------------------------

print("\nVALIDATION")

print(con.execute("""
    SELECT
        COUNT(*) AS total_transitions,

        COUNT(DISTINCT user_id)
            AS unique_customers,

        COUNT(*) FILTER (
            WHERE has_previous_purchase = 0
        ) AS missing_previous_purchase_timestamp,

        COUNT(*) FILTER (
            WHERE purchased_next_month = 1
              AND days_to_next_purchase IS NULL
        ) AS returning_customers_missing_intervals,

        COUNT(*) FILTER (
            WHERE days_to_next_purchase < 0
        ) AS negative_purchase_intervals,

        COUNT(*) FILTER (
            WHERE purchased_next_month = 0
              AND next_month_purchase_sessions > 0
        ) AS purchase_join_mismatches,

        COUNT(*) FILTER (
            WHERE same_products > 0
              AND (
                  purchased_next_month = 0
                  OR has_previous_purchase = 0
              )
        ) AS invalid_product_matches,

        COUNT(*) FILTER (
            WHERE same_categories > 0
              AND (
                  purchased_next_month = 0
                  OR has_previous_purchase = 0
              )
        ) AS invalid_category_matches,

        COUNT(*) FILTER (
            WHERE same_brands > 0
              AND (
                  purchased_next_month = 0
                  OR has_previous_purchase = 0
              )
        ) AS invalid_brand_matches,

        COUNT(*) FILTER (
            WHERE purchased_next_month = 1
              AND (
                  next_month_purchase_sessions = 0
                  OR first_next_purchase_time IS NULL
              )
        ) AS missing_next_purchase_details

    FROM repeat_purchase_analysis
""").df().to_string(index=False))


# --------------------------------------------------
# 16. SAVE RESULTS
# --------------------------------------------------

con.execute(f"""
    COPY repeat_purchase_analysis
    TO '{OUTPUT_FILE}'
    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

print(f"\nSaved: {OUTPUT_FILE}")

con.close()
