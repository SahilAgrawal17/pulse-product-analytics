
import duckdb

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

# --------------------------------------------------
# 1. LOAD POTENTIAL LOYAL TRANSITIONS
# --------------------------------------------------

print("Loading Potential loyal transitions...")

con.execute("""
    CREATE OR REPLACE TABLE transitions AS

    SELECT
        user_id,
        snapshot_month,
        CAST(next_month AS TIMESTAMP) AS next_month_start,
        CAST(
            next_month + INTERVAL '1 month'
            AS TIMESTAMP
        ) AS next_month_end_exclusive

    FROM read_parquet(
        'data/processed/rfm_potential_loyal_returner_profile.parquet'
    )
""")

# --------------------------------------------------
# 2. LOAD PURCHASE EVENTS
# --------------------------------------------------

print("Loading purchase events...")

con.execute("""
    CREATE OR REPLACE TABLE purchase_events AS

    SELECT DISTINCT
        user_id,
        user_session,
        event_time,
        product_id

    FROM read_parquet([
        'data/processed/2019-10.parquet',
        'data/processed/2019-11.parquet',
        'data/processed/2019-12.parquet',
        'data/processed/2020-01.parquet',
        'data/processed/2020-02.parquet',
        'data/processed/2020-03.parquet',
        'data/processed/2020-04.parquet'
    ])

    WHERE event_type = 'purchase'
      AND user_id IS NOT NULL
      AND user_session IS NOT NULL
      AND product_id IS NOT NULL
""")

# --------------------------------------------------
# 3. IDENTIFY PREVIOUS PURCHASE SESSION
# --------------------------------------------------

print("Identifying previous purchase sessions...")

con.execute("""
    CREATE OR REPLACE TABLE previous_purchase_session AS

    WITH session_last_event AS (

        SELECT
            t.user_id,
            t.snapshot_month,
            p.user_session,
            MAX(p.event_time) AS last_event_time

        FROM transitions t

        INNER JOIN purchase_events p
            ON t.user_id = p.user_id
           AND p.event_time < t.next_month_start

        GROUP BY
            t.user_id,
            t.snapshot_month,
            p.user_session
    )

    SELECT *

    FROM session_last_event

    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY user_id, snapshot_month
        ORDER BY last_event_time DESC, user_session DESC
    ) = 1
""")

# --------------------------------------------------
# 4. EXTRACT PREVIOUS-SESSION PRODUCTS
# --------------------------------------------------

print("Extracting previous-session products...")

con.execute("""
    CREATE OR REPLACE TABLE previous_session_products AS

    SELECT DISTINCT
        s.user_id,
        s.snapshot_month,
        p.product_id

    FROM previous_purchase_session s

    INNER JOIN purchase_events p
        ON s.user_id = p.user_id
       AND s.user_session = p.user_session
""")

# --------------------------------------------------
# 5. EXTRACT NEXT-MONTH PRODUCTS
# --------------------------------------------------

print("Extracting next-month products...")

con.execute("""
    CREATE OR REPLACE TABLE next_month_products AS

    SELECT DISTINCT
        t.user_id,
        t.snapshot_month,
        p.product_id

    FROM transitions t

    INNER JOIN purchase_events p
        ON t.user_id = p.user_id
       AND p.event_time >= t.next_month_start
       AND p.event_time < t.next_month_end_exclusive
""")

# --------------------------------------------------
# 6. PROFILE PREVIOUS AND NEXT-MONTH PRODUCT ACTIVITY
# --------------------------------------------------

print("Profiling product activity...")

con.execute("""
    CREATE OR REPLACE TABLE transition_product_profile AS

    SELECT
        t.user_id,
        t.snapshot_month,

        COUNT(DISTINCT p.product_id)
            AS previous_session_product_count,

        COUNT(DISTINCT n.product_id)
            AS next_month_product_count

    FROM transitions t

    LEFT JOIN previous_session_products p
        ON t.user_id = p.user_id
       AND t.snapshot_month = p.snapshot_month

    LEFT JOIN next_month_products n
        ON t.user_id = n.user_id
       AND t.snapshot_month = n.snapshot_month

    GROUP BY
        t.user_id,
        t.snapshot_month
""")

# --------------------------------------------------
# 7. IDENTIFY SAME-PRODUCT AND DIFFERENT-PRODUCT
#    TRANSITIONS
# --------------------------------------------------

print("Identifying product transitions...")

con.execute("""
    CREATE OR REPLACE TABLE product_transitions AS

    SELECT
        p.user_id,
        p.snapshot_month,
        p.product_id AS source_product_id,
        n.product_id AS destination_product_id,

        CASE
            WHEN p.product_id = n.product_id
                THEN 'Same product'
            ELSE 'Different product'
        END AS transition_type

    FROM previous_session_products p

    INNER JOIN next_month_products n
        ON p.user_id = n.user_id
       AND p.snapshot_month = n.snapshot_month
""")

# --------------------------------------------------
# 8. OVERALL PRODUCT TRANSITION SUMMARY
# --------------------------------------------------

print("\nOVERALL PRODUCT TRANSITION SUMMARY\n")

con.sql("""
    SELECT
        transition_type,

        COUNT(*) AS product_transitions,

        COUNT(
            DISTINCT CAST(user_id AS VARCHAR)
            || '|'
            || CAST(snapshot_month AS VARCHAR)
        ) AS customer_transitions,

        COUNT(DISTINCT user_id) AS unique_customers,

        ROUND(
            COUNT(*) * 100.0
            / SUM(COUNT(*)) OVER (),
            2
        ) AS transition_pct

    FROM product_transitions

    GROUP BY transition_type

    ORDER BY transition_type
""").show()

# --------------------------------------------------
# 9. BUILD DIFFERENT-PRODUCT PAIR COUNTS
# --------------------------------------------------

print("\nBuilding product-to-product transition pairs...")

con.execute("""
    CREATE OR REPLACE TABLE product_pair_counts AS

    SELECT
        source_product_id,
        destination_product_id,

        COUNT(*) AS transition_count,

        COUNT(DISTINCT user_id) AS unique_customers,

        COUNT(
            DISTINCT CAST(user_id AS VARCHAR)
            || '|'
            || CAST(snapshot_month AS VARCHAR)
        ) AS customer_month_transitions

    FROM product_transitions

    WHERE transition_type = 'Different product'

    GROUP BY
        source_product_id,
        destination_product_id
""")

# --------------------------------------------------
# 10. CALCULATE SOURCE PRODUCT BASE
# --------------------------------------------------

print("Calculating source product bases...")

con.execute("""
    CREATE OR REPLACE TABLE source_product_counts AS

    SELECT
        product_id AS source_product_id,

        COUNT(*) AS source_customer_transitions,

        COUNT(DISTINCT user_id) AS source_unique_customers

    FROM previous_session_products

    GROUP BY product_id
""")

# --------------------------------------------------
# 11. CALCULATE DESTINATION PRODUCT POPULARITY
# --------------------------------------------------

print("Calculating destination product popularity...")

con.execute("""
    CREATE OR REPLACE TABLE destination_product_counts AS

    SELECT
        product_id AS destination_product_id,

        COUNT(*) AS destination_customer_transitions,

        COUNT(DISTINCT user_id) AS destination_unique_customers

    FROM next_month_products

    GROUP BY product_id
""")

# --------------------------------------------------
# 12. BUILD PRODUCT TRANSITION PERFORMANCE TABLE
# --------------------------------------------------

print("Calculating product transition rates...")

con.execute("""
    CREATE OR REPLACE TABLE product_transition_performance AS

    SELECT
        p.source_product_id,
        p.destination_product_id,

        p.transition_count,
        p.unique_customers,
        p.customer_month_transitions,

        s.source_customer_transitions,
        s.source_unique_customers,

        d.destination_customer_transitions,
        d.destination_unique_customers,

        ROUND(
            p.customer_month_transitions * 100.0
            / NULLIF(s.source_customer_transitions, 0),
            2
        ) AS source_to_destination_rate_pct

    FROM product_pair_counts p

    INNER JOIN source_product_counts s
        ON p.source_product_id = s.source_product_id

    INNER JOIN destination_product_counts d
        ON p.destination_product_id = d.destination_product_id
""")

# --------------------------------------------------
# 13. TOP PRODUCT-TO-PRODUCT TRANSITIONS
# --------------------------------------------------

print("\nTOP 50 PRODUCT-TO-PRODUCT TRANSITIONS\n")

con.sql("""
    SELECT
        source_product_id,
        destination_product_id,

        transition_count,
        unique_customers,

        source_customer_transitions,

        source_to_destination_rate_pct

    FROM product_transition_performance

    WHERE customer_month_transitions >= 20

    ORDER BY
        customer_month_transitions DESC,
        unique_customers DESC

    LIMIT 50
""").show()

# --------------------------------------------------
# 14. TOP DESTINATION PRODUCTS
# --------------------------------------------------

print("\nTOP 30 NEXT-MONTH DESTINATION PRODUCTS\n")

con.sql("""
    SELECT
        destination_product_id,

        destination_customer_transitions,
        destination_unique_customers

    FROM destination_product_counts

    ORDER BY
        destination_customer_transitions DESC

    LIMIT 30
""").show()

# --------------------------------------------------
# 15. TOP SOURCE PRODUCTS
# --------------------------------------------------

print("\nTOP 30 PREVIOUS-SESSION SOURCE PRODUCTS\n")

con.sql("""
    SELECT
        source_product_id,

        source_customer_transitions,
        source_unique_customers

    FROM source_product_counts

    ORDER BY
        source_customer_transitions DESC

    LIMIT 30
""").show()

# --------------------------------------------------
# 16. MONTHLY PRODUCT TRANSITION SUMMARY
# --------------------------------------------------

print("\nMONTHLY PRODUCT TRANSITION SUMMARY\n")

con.sql("""
    SELECT
        snapshot_month,

        COUNT(*) AS product_transitions,

        COUNT(*) FILTER (
            WHERE transition_type = 'Same product'
        ) AS same_product_transitions,

        COUNT(*) FILTER (
            WHERE transition_type = 'Different product'
        ) AS different_product_transitions,

        ROUND(
            COUNT(*) FILTER (
                WHERE transition_type = 'Same product'
            ) * 100.0 / COUNT(*),
            2
        ) AS same_product_pct,

        ROUND(
            COUNT(*) FILTER (
                WHERE transition_type = 'Different product'
            ) * 100.0 / COUNT(*),
            2
        ) AS different_product_pct

    FROM product_transitions

    GROUP BY snapshot_month

    ORDER BY snapshot_month
""").show()

# --------------------------------------------------
# 17. PRODUCT TRANSITION SUPPORT DISTRIBUTION
# --------------------------------------------------

print("\nPRODUCT PAIR SUPPORT DISTRIBUTION\n")

con.sql("""
    SELECT
        CASE
            WHEN customer_month_transitions = 1
                THEN '1 transition'
            WHEN customer_month_transitions BETWEEN 2 AND 4
                THEN '2-4 transitions'
            WHEN customer_month_transitions BETWEEN 5 AND 9
                THEN '5-9 transitions'
            WHEN customer_month_transitions BETWEEN 10 AND 19
                THEN '10-19 transitions'
            ELSE '20+ transitions'
        END AS support_band,

        COUNT(*) AS product_pairs,

        SUM(customer_month_transitions)
            AS total_customer_month_transitions,

        SUM(unique_customers)
            AS summed_unique_customers

    FROM product_transition_performance

    GROUP BY support_band

    ORDER BY
        CASE support_band
            WHEN '1 transition' THEN 1
            WHEN '2-4 transitions' THEN 2
            WHEN '5-9 transitions' THEN 3
            WHEN '10-19 transitions' THEN 4
            ELSE 5
        END
""").show()

# --------------------------------------------------
# 18. VALIDATION
# --------------------------------------------------

print("\nVALIDATION\n")

con.sql("""
    SELECT
        (
            SELECT COUNT(*)
            FROM transitions
        ) AS total_transitions,

        (
            SELECT COUNT(*)
            FROM previous_session_products
        ) AS previous_session_product_rows,

        (
            SELECT COUNT(*)
            FROM next_month_products
        ) AS next_month_product_rows,

        (
            SELECT COUNT(*)
            FROM product_transitions
        ) AS total_product_pairs,

        (
            SELECT COUNT(*)
            FROM product_transition_performance
        ) AS aggregated_product_pairs,

        (
            SELECT COUNT(*)
            FROM product_transitions
            WHERE source_product_id = destination_product_id
        ) AS same_product_pairs,

        (
            SELECT COUNT(*)
            FROM product_transitions
            WHERE source_product_id <> destination_product_id
        ) AS different_product_pairs,

        (
            SELECT COUNT(*)
            FROM product_transition_performance
            WHERE source_to_destination_rate_pct > 100
        ) AS invalid_transition_rates
""").show()

# --------------------------------------------------
# 19. SAVE OUTPUTS
# --------------------------------------------------

print("\nSaving product transition analysis...")

con.execute("""
    COPY product_transition_performance

    TO 'data/processed/rfm_potential_loyal_product_transitions.parquet'

    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

con.execute("""
    COPY product_transitions

    TO 'data/processed/rfm_potential_loyal_product_transition_events.parquet'

    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

print(
    "Saved: data/processed/rfm_potential_loyal_product_transitions.parquet"
)

print(
    "Saved: data/processed/rfm_potential_loyal_product_transition_events.parquet"
)

con.close()
