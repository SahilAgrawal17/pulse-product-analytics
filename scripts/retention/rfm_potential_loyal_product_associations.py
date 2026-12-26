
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
        CAST(next_month AS TIMESTAMP) AS next_month_start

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
    CREATE OR REPLACE TABLE previous_purchase_sessions AS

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

    SELECT
        user_id,
        user_session,
        last_event_time

    FROM session_last_event

    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY user_id, snapshot_month
        ORDER BY last_event_time DESC, user_session DESC
    ) = 1
""")

# A session may be selected in multiple monthly transitions.
# Count each unique user-session only once.

con.execute("""
    CREATE OR REPLACE TABLE eligible_sessions AS

    SELECT DISTINCT
        user_id,
        user_session

    FROM previous_purchase_sessions
""")

# --------------------------------------------------
# 4. EXTRACT DISTINCT PRODUCTS PER SESSION
# --------------------------------------------------

print("Extracting products purchased together...")

con.execute("""
    CREATE OR REPLACE TABLE session_products AS

    SELECT DISTINCT
        e.user_id,
        e.user_session,
        p.product_id

    FROM eligible_sessions e

    INNER JOIN purchase_events p
        ON e.user_id = p.user_id
       AND e.user_session = p.user_session
""")

# --------------------------------------------------
# 5. CALCULATE SESSION-LEVEL PRODUCT COUNTS
# --------------------------------------------------

print("Calculating session-level product counts...")

con.execute("""
    CREATE OR REPLACE TABLE session_product_counts AS

    SELECT
        user_id,
        user_session,
        COUNT(DISTINCT product_id) AS product_count

    FROM session_products

    GROUP BY
        user_id,
        user_session
""")

# --------------------------------------------------
# 6. IDENTIFY SESSIONS WITH MULTIPLE PRODUCTS
# --------------------------------------------------

print("Identifying multi-product purchase sessions...")

con.execute("""
    CREATE OR REPLACE TABLE multi_product_sessions AS

    SELECT
        user_id,
        user_session,
        product_count

    FROM session_product_counts

    WHERE product_count >= 2
""")

# --------------------------------------------------
# 7. COUNT PRODUCT-LEVEL SESSION FREQUENCY
# --------------------------------------------------

print("Calculating individual product frequencies...")

con.execute("""
    CREATE OR REPLACE TABLE product_session_counts AS

    SELECT
        p.product_id,

        COUNT(*) AS sessions_containing_product,

        COUNT(DISTINCT p.user_id) AS unique_customers

    FROM session_products p

    INNER JOIN eligible_sessions e
        ON p.user_id = e.user_id
       AND p.user_session = e.user_session

    GROUP BY p.product_id
""")

# --------------------------------------------------
# 8. GENERATE UNORDERED PRODUCT PAIRS
# --------------------------------------------------

print("Generating product combinations...")

# product_id_1 < product_id_2 ensures that
# each unordered pair is counted only once.

con.execute("""
    CREATE OR REPLACE TABLE product_pair_counts AS

    SELECT
        a.product_id AS product_id_1,
        b.product_id AS product_id_2,

        COUNT(*) AS sessions_containing_pair,

        COUNT(DISTINCT a.user_id) AS unique_customers

    FROM session_products a

    INNER JOIN session_products b
        ON a.user_id = b.user_id
       AND a.user_session = b.user_session
       AND a.product_id < b.product_id

    GROUP BY
        a.product_id,
        b.product_id
""")

# --------------------------------------------------
# 9. CALCULATE ASSOCIATION METRICS
# --------------------------------------------------

print("Calculating support, confidence and lift...")

con.execute("""
    CREATE OR REPLACE TABLE product_associations AS

    WITH session_base AS (

        SELECT
            COUNT(*) AS total_eligible_sessions

        FROM eligible_sessions
    ),

    pair_metrics AS (

        SELECT
            p.product_id_1,
            p.product_id_2,

            p.sessions_containing_pair,
            p.unique_customers,

            s1.sessions_containing_product
                AS sessions_with_product_1,

            s2.sessions_containing_product
                AS sessions_with_product_2,

            s1.unique_customers
                AS customers_with_product_1,

            s2.unique_customers
                AS customers_with_product_2,

            b.total_eligible_sessions

        FROM product_pair_counts p

        INNER JOIN product_session_counts s1
            ON p.product_id_1 = s1.product_id

        INNER JOIN product_session_counts s2
            ON p.product_id_2 = s2.product_id

        CROSS JOIN session_base b
    )

    SELECT
        product_id_1,
        product_id_2,

        sessions_containing_pair,
        unique_customers,

        sessions_with_product_1,
        sessions_with_product_2,

        total_eligible_sessions,

        ROUND(
            sessions_containing_pair * 100.0
            / NULLIF(total_eligible_sessions, 0),
            4
        ) AS support_pct,

        ROUND(
            sessions_containing_pair * 100.0
            / NULLIF(sessions_with_product_1, 0),
            2
        ) AS confidence_1_to_2_pct,

        ROUND(
            sessions_containing_pair * 100.0
            / NULLIF(sessions_with_product_2, 0),
            2
        ) AS confidence_2_to_1_pct,

        ROUND(
            (
                sessions_containing_pair * 1.0
                / NULLIF(total_eligible_sessions, 0)
            )
            /
            (
                (sessions_with_product_1 * 1.0
                    / NULLIF(total_eligible_sessions, 0))
                *
                (sessions_with_product_2 * 1.0
                    / NULLIF(total_eligible_sessions, 0))
            ),
            3
        ) AS lift

    FROM pair_metrics
""")

# --------------------------------------------------
# 10. OVERALL SESSION SUMMARY
# --------------------------------------------------

print("\nPURCHASE SESSION SUMMARY\n")

con.sql("""
    SELECT
        COUNT(*) AS total_eligible_sessions,

        COUNT(*) FILTER (
            WHERE product_count = 1
        ) AS single_product_sessions,

        COUNT(*) FILTER (
            WHERE product_count >= 2
        ) AS multi_product_sessions,

        ROUND(
            COUNT(*) FILTER (
                WHERE product_count >= 2
            ) * 100.0 / COUNT(*),
            2
        ) AS multi_product_session_pct,

        ROUND(
            AVG(product_count),
            2
        ) AS avg_products_per_session,

        MEDIAN(product_count) AS median_products_per_session,

        MAX(product_count) AS max_products_per_session

    FROM session_product_counts
""").show()

# --------------------------------------------------
# 11. PRODUCT PAIR FREQUENCY SUMMARY
# --------------------------------------------------

print("\nPRODUCT PAIR FREQUENCY SUMMARY\n")

con.sql("""
    SELECT
        COUNT(*) AS total_product_pairs,

        COUNT(*) FILTER (
            WHERE sessions_containing_pair = 1
        ) AS pairs_occurring_once,

        COUNT(*) FILTER (
            WHERE sessions_containing_pair BETWEEN 2 AND 4
        ) AS pairs_occurring_2_to_4_times,

        COUNT(*) FILTER (
            WHERE sessions_containing_pair BETWEEN 5 AND 9
        ) AS pairs_occurring_5_to_9_times,

        COUNT(*) FILTER (
            WHERE sessions_containing_pair BETWEEN 10 AND 19
        ) AS pairs_occurring_10_to_19_times,

        COUNT(*) FILTER (
            WHERE sessions_containing_pair >= 20
        ) AS pairs_occurring_20_plus_times

    FROM product_pair_counts
""").show()

# --------------------------------------------------
# 12. MOST FREQUENTLY PURCHASED PRODUCT PAIRS
# --------------------------------------------------

print("\nTOP 50 MOST FREQUENT PRODUCT PAIRS\n")

con.sql("""
    SELECT
        product_id_1,
        product_id_2,

        sessions_containing_pair,
        unique_customers,

        support_pct,
        confidence_1_to_2_pct,
        confidence_2_to_1_pct,
        lift

    FROM product_associations

    WHERE sessions_containing_pair >= 5

    ORDER BY
        sessions_containing_pair DESC,
        lift DESC

    LIMIT 50
""").show()

# --------------------------------------------------
# 13. STRONGEST PRODUCT ASSOCIATIONS BY LIFT
# --------------------------------------------------

print("\nTOP 30 PRODUCT ASSOCIATIONS BY LIFT\n")

con.sql("""
    SELECT
        product_id_1,
        product_id_2,

        sessions_containing_pair,
        unique_customers,

        support_pct,
        confidence_1_to_2_pct,
        confidence_2_to_1_pct,
        lift

    FROM product_associations

    WHERE sessions_containing_pair >= 20

    ORDER BY
        lift DESC,
        sessions_containing_pair DESC

    LIMIT 30
""").show()

# --------------------------------------------------
# 14. TOP PRODUCTS IN MULTI-PRODUCT SESSIONS
# --------------------------------------------------

print("\nTOP 30 PRODUCTS IN MULTI-PRODUCT SESSIONS\n")

con.sql("""
    SELECT
        p.product_id,

        COUNT(*) AS multi_product_sessions,

        COUNT(DISTINCT p.user_id) AS unique_customers,

        ROUND(
            COUNT(*) * 100.0
            / (
                SELECT COUNT(*)
                FROM multi_product_sessions
            ),
            2
        ) AS pct_of_multi_product_sessions

    FROM session_products p

    INNER JOIN multi_product_sessions m
        ON p.user_id = m.user_id
       AND p.user_session = m.user_session

    GROUP BY p.product_id

    ORDER BY multi_product_sessions DESC

    LIMIT 30
""").show()

# --------------------------------------------------
# 15. VALIDATION
# --------------------------------------------------

print("\nVALIDATION\n")

con.sql("""
    SELECT

        (
            SELECT COUNT(*)
            FROM eligible_sessions
        ) AS eligible_sessions,

        (
            SELECT COUNT(*)
            FROM session_product_counts
        ) AS sessions_with_products,

        (
            SELECT COUNT(*)
            FROM multi_product_sessions
        ) AS multi_product_sessions,

        (
            SELECT COUNT(*)
            FROM product_pair_counts
        ) AS total_product_pairs,

        (
            SELECT COUNT(*)
            FROM product_associations
        ) AS association_rows,

        (
            SELECT COUNT(*)
            FROM product_associations
            WHERE product_id_1 >= product_id_2
        ) AS invalid_pair_order,

        (
            SELECT COUNT(*)
            FROM product_associations
            WHERE lift IS NULL OR lift <= 0
        ) AS invalid_lift_values,

        (
            SELECT COUNT(*)
            FROM product_associations
            WHERE confidence_1_to_2_pct > 100
               OR confidence_2_to_1_pct > 100
        ) AS invalid_confidence_values,

        (
            SELECT COUNT(*)
            FROM session_product_counts
            WHERE product_count < 1
        ) AS invalid_session_product_counts

""").show()

# --------------------------------------------------
# 16. SAVE OUTPUTS
# --------------------------------------------------

print("\nSaving product association analysis...")

con.execute("""
    COPY product_associations

    TO 'data/processed/rfm_potential_loyal_product_associations.parquet'

    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

con.execute("""
    COPY product_pair_counts

    TO 'data/processed/rfm_potential_loyal_product_pair_counts.parquet'

    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

con.execute("""
    COPY session_product_counts

    TO 'data/processed/rfm_potential_loyal_session_product_counts.parquet'

    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

print(
    "Saved: data/processed/rfm_potential_loyal_product_associations.parquet"
)

print(
    "Saved: data/processed/rfm_potential_loyal_product_pair_counts.parquet"
)

print(
    "Saved: data/processed/rfm_potential_loyal_session_product_counts.parquet"
)

con.close()
