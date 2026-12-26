
import duckdb

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

# --------------------------------------------------
# 1. LOAD POTENTIAL LOYAL RETURNER TRANSITIONS
# --------------------------------------------------

print("Loading Potential loyal transitions...")

con.execute("""
    CREATE OR REPLACE TABLE transitions AS

    SELECT
        *,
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
# 2. LOAD AND DEDUPLICATE PURCHASE EVENTS
# --------------------------------------------------

print("Loading purchase events...")

con.execute("""
    CREATE OR REPLACE TABLE purchase_events AS

    SELECT DISTINCT
        user_id,
        user_session,
        event_time,
        product_id,
        NULLIF(TRIM(category_code), '') AS category_code,
        NULLIF(LOWER(TRIM(brand)), '') AS brand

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
""")

# --------------------------------------------------
# 3. IDENTIFY THE PREVIOUS PURCHASE SESSION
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
# 4. EXTRACT ITEMS FROM THE PREVIOUS PURCHASE SESSION
# --------------------------------------------------

print("Extracting previous-session purchase items...")

con.execute("""
    CREATE OR REPLACE TABLE previous_session_items AS

    SELECT DISTINCT
        s.user_id,
        s.snapshot_month,
        p.product_id,
        p.category_code,
        p.brand

    FROM previous_purchase_session s

    INNER JOIN purchase_events p
        ON s.user_id = p.user_id
       AND s.user_session = p.user_session
""")

# --------------------------------------------------
# 5. EXTRACT NEXT-MONTH PURCHASE ITEMS
# --------------------------------------------------

print("Extracting next-month purchase items...")

con.execute("""
    CREATE OR REPLACE TABLE next_month_items AS

    SELECT DISTINCT
        t.user_id,
        t.snapshot_month,
        p.product_id,
        p.category_code,
        p.brand

    FROM transitions t

    INNER JOIN purchase_events p
        ON t.user_id = p.user_id
       AND p.event_time >= t.next_month_start
       AND p.event_time < t.next_month_end_exclusive
""")

# --------------------------------------------------
# 6. PROFILE NEXT-MONTH PURCHASE DIVERSITY
# --------------------------------------------------

print("Profiling next-month purchase diversity...")

con.execute("""
    CREATE OR REPLACE TABLE next_month_profile AS

    SELECT
        user_id,
        snapshot_month,

        COUNT(DISTINCT product_id)
            AS next_month_distinct_products,

        COUNT(DISTINCT category_code)
            AS next_month_distinct_categories,

        COUNT(DISTINCT brand)
            AS next_month_distinct_brands,

        COUNT(*) FILTER (
            WHERE category_code IS NULL
        ) AS next_month_missing_category_items,

        COUNT(*) FILTER (
            WHERE brand IS NULL
        ) AS next_month_missing_brand_items

    FROM next_month_items

    GROUP BY
        user_id,
        snapshot_month
""")

# --------------------------------------------------
# 7. COUNT MISSING METADATA IN PREVIOUS SESSIONS
# --------------------------------------------------

print("Checking previous-session metadata completeness...")

con.execute("""
    CREATE OR REPLACE TABLE previous_session_metadata AS

    SELECT
        user_id,
        snapshot_month,

        COUNT(*) FILTER (
            WHERE category_code IS NULL
        ) AS previous_session_missing_category_items,

        COUNT(*) FILTER (
            WHERE brand IS NULL
        ) AS previous_session_missing_brand_items

    FROM previous_session_items

    GROUP BY
        user_id,
        snapshot_month
""")

# --------------------------------------------------
# 8. IDENTIFY PRODUCT AFFINITY
# --------------------------------------------------

print("Calculating product affinity...")

con.execute("""
    CREATE OR REPLACE TABLE product_affinity AS

    SELECT
        p.user_id,
        p.snapshot_month,

        COUNT(DISTINCT p.product_id)
            AS overlapping_products

    FROM previous_session_items p

    INNER JOIN next_month_items n
        ON p.user_id = n.user_id
       AND p.snapshot_month = n.snapshot_month
       AND p.product_id = n.product_id

    WHERE p.product_id IS NOT NULL

    GROUP BY
        p.user_id,
        p.snapshot_month
""")

# --------------------------------------------------
# 9. IDENTIFY CATEGORY AFFINITY
# --------------------------------------------------

print("Calculating category affinity...")

con.execute("""
    CREATE OR REPLACE TABLE category_affinity AS

    SELECT
        p.user_id,
        p.snapshot_month,

        COUNT(DISTINCT p.category_code)
            AS overlapping_categories

    FROM previous_session_items p

    INNER JOIN next_month_items n
        ON p.user_id = n.user_id
       AND p.snapshot_month = n.snapshot_month
       AND p.category_code = n.category_code

    WHERE p.category_code IS NOT NULL

    GROUP BY
        p.user_id,
        p.snapshot_month
""")

# --------------------------------------------------
# 10. IDENTIFY BRAND AFFINITY
# --------------------------------------------------

print("Calculating brand affinity...")

con.execute("""
    CREATE OR REPLACE TABLE brand_affinity AS

    SELECT
        p.user_id,
        p.snapshot_month,

        COUNT(DISTINCT p.brand)
            AS overlapping_brands

    FROM previous_session_items p

    INNER JOIN next_month_items n
        ON p.user_id = n.user_id
       AND p.snapshot_month = n.snapshot_month
       AND p.brand = n.brand

    WHERE p.brand IS NOT NULL

    GROUP BY
        p.user_id,
        p.snapshot_month
""")

# --------------------------------------------------
# 11. BUILD TRANSITION-LEVEL AFFINITY TABLE
# --------------------------------------------------

print("Building transition-level affinity table...")

con.execute("""
    CREATE OR REPLACE TABLE potential_loyal_affinity AS

    SELECT
        t.*,

        -- Next-month diversity
        COALESCE(
            n.next_month_distinct_products, 0
        ) AS next_month_distinct_products,

        COALESCE(
            n.next_month_distinct_categories, 0
        ) AS next_month_distinct_categories,

        COALESCE(
            n.next_month_distinct_brands, 0
        ) AS next_month_distinct_brands,

        COALESCE(
            n.next_month_missing_category_items, 0
        ) AS next_month_missing_category_items,

        COALESCE(
            n.next_month_missing_brand_items, 0
        ) AS next_month_missing_brand_items,

        -- Previous-session metadata completeness
        COALESCE(
            m.previous_session_missing_category_items, 0
        ) AS previous_session_missing_category_items,

        COALESCE(
            m.previous_session_missing_brand_items, 0
        ) AS previous_session_missing_brand_items,

        -- Product overlap
        COALESCE(
            p.overlapping_products, 0
        ) AS overlapping_products,

        -- Category overlap
        COALESCE(
            c.overlapping_categories, 0
        ) AS overlapping_categories,

        -- Brand overlap
        COALESCE(
            b.overlapping_brands, 0
        ) AS overlapping_brands

    FROM transitions t

    LEFT JOIN next_month_profile n
        ON t.user_id = n.user_id
       AND t.snapshot_month = n.snapshot_month

    LEFT JOIN previous_session_metadata m
        ON t.user_id = m.user_id
       AND t.snapshot_month = m.snapshot_month

    LEFT JOIN product_affinity p
        ON t.user_id = p.user_id
       AND t.snapshot_month = p.snapshot_month

    LEFT JOIN category_affinity c
        ON t.user_id = c.user_id
       AND t.snapshot_month = c.snapshot_month

    LEFT JOIN brand_affinity b
        ON t.user_id = b.user_id
       AND t.snapshot_month = b.snapshot_month
""")

# --------------------------------------------------
# 12. RETURNER VS NON-RETURNER DIVERSITY PROFILE
# --------------------------------------------------

print("\nRETURNER VS NON-RETURNER DIVERSITY PROFILE\n")

con.sql("""
    SELECT
        return_status,
        COUNT(*) AS customer_transitions,

        ROUND(
            COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (),
            2
        ) AS customer_pct,

        ROUND(AVG(previous_session_products), 2)
            AS avg_previous_session_products,

        ROUND(AVG(previous_session_categories), 2)
            AS avg_previous_session_categories,

        ROUND(AVG(previous_session_brands), 2)
            AS avg_previous_session_brands,

        ROUND(AVG(previous_session_missing_category_items), 2)
            AS avg_missing_category_items,

        ROUND(AVG(previous_session_missing_brand_items), 2)
            AS avg_missing_brand_items

    FROM potential_loyal_affinity

    GROUP BY return_status

    ORDER BY return_status
""").show()

# --------------------------------------------------
# 13. CLASSIFY DIVERSITY BANDS
# --------------------------------------------------

print("\nRETURN RATE BY PREVIOUS-SESSION DIVERSITY\n")

con.execute("""
    CREATE OR REPLACE TABLE diversity_bands AS

    SELECT
        user_id,
        snapshot_month,
        return_status,

        'Product' AS diversity_type,

        CASE
            WHEN previous_session_products = 0 THEN '0 products'
            WHEN previous_session_products = 1 THEN '1 product'
            WHEN previous_session_products = 2 THEN '2 products'
            WHEN previous_session_products BETWEEN 3 AND 4 THEN '3-4 products'
            ELSE '5+ products'
        END AS diversity_band

    FROM potential_loyal_affinity

    UNION ALL

    SELECT
        user_id,
        snapshot_month,
        return_status,

        'Category' AS diversity_type,

        CASE
            WHEN previous_session_categories = 0 THEN '0 known categories'
            WHEN previous_session_categories = 1 THEN '1 category'
            WHEN previous_session_categories = 2 THEN '2 categories'
            WHEN previous_session_categories BETWEEN 3 AND 4 THEN '3-4 categories'
            ELSE '5+ categories'
        END AS diversity_band

    FROM potential_loyal_affinity

    UNION ALL

    SELECT
        user_id,
        snapshot_month,
        return_status,

        'Brand' AS diversity_type,

        CASE
            WHEN previous_session_brands = 0 THEN '0 known brands'
            WHEN previous_session_brands = 1 THEN '1 brand'
            WHEN previous_session_brands = 2 THEN '2 brands'
            WHEN previous_session_brands BETWEEN 3 AND 4 THEN '3-4 brands'
            ELSE '5+ brands'
        END AS diversity_band

    FROM potential_loyal_affinity
""")

con.sql("""
    SELECT
        diversity_type,
        diversity_band,

        COUNT(*) AS customer_transitions,

        COUNT(*) FILTER (
            WHERE return_status = 'Returned'
        ) AS returning_customers,

        ROUND(
            COUNT(*) FILTER (
                WHERE return_status = 'Returned'
            ) * 100.0 / COUNT(*),
            2
        ) AS next_month_purchase_rate_pct

    FROM diversity_bands

    GROUP BY
        diversity_type,
        diversity_band

    ORDER BY
        diversity_type,
        CASE diversity_band
            WHEN '0 products' THEN 0
            WHEN '0 known categories' THEN 0
            WHEN '0 known brands' THEN 0
            WHEN '1 product' THEN 1
            WHEN '1 category' THEN 1
            WHEN '1 brand' THEN 1
            WHEN '2 products' THEN 2
            WHEN '2 categories' THEN 2
            WHEN '2 brands' THEN 2
            WHEN '3-4 products' THEN 3
            WHEN '3-4 categories' THEN 3
            WHEN '3-4 brands' THEN 3
            ELSE 4
        END
""").show()

# --------------------------------------------------
# 14. NEXT-MONTH AFFINITY AMONG RETURNERS
# --------------------------------------------------

print("\nNEXT-MONTH AFFINITY AMONG RETURNERS\n")

con.sql("""
    SELECT
        COUNT(*) AS returning_transitions,

        ROUND(
            AVG(
                CASE
                    WHEN overlapping_products > 0 THEN 1.0
                    ELSE 0.0
                END
            ) * 100,
            2
        ) AS pct_with_same_product,

        ROUND(
            AVG(
                CASE
                    WHEN overlapping_categories > 0 THEN 1.0
                    ELSE 0.0
                END
            ) * 100,
            2
        ) AS pct_with_same_category,

        ROUND(
            AVG(
                CASE
                    WHEN overlapping_brands > 0 THEN 1.0
                    ELSE 0.0
                END
            ) * 100,
            2
        ) AS pct_with_same_brand,

        ROUND(
            AVG(
                overlapping_products * 100.0
                / NULLIF(next_month_distinct_products, 0)
            ),
            2
        ) AS avg_next_month_product_overlap_pct,

        ROUND(
            AVG(
                overlapping_categories * 100.0
                / NULLIF(next_month_distinct_categories, 0)
            ),
            2
        ) AS avg_next_month_category_overlap_pct,

        ROUND(
            AVG(
                overlapping_brands * 100.0
                / NULLIF(next_month_distinct_brands, 0)
            ),
            2
        ) AS avg_next_month_brand_overlap_pct

    FROM potential_loyal_affinity

    WHERE return_status = 'Returned'
""").show()

# --------------------------------------------------
# 15. MONTHLY AFFINITY COMPARISON
# --------------------------------------------------

print("\nMONTHLY RETURNER AFFINITY COMPARISON\n")

con.sql("""
    SELECT
        snapshot_month,

        COUNT(*) AS returning_transitions,

        ROUND(
            AVG(
                CASE
                    WHEN overlapping_products > 0 THEN 1.0
                    ELSE 0.0
                END
            ) * 100,
            2
        ) AS same_product_pct,

        ROUND(
            AVG(
                CASE
                    WHEN overlapping_categories > 0 THEN 1.0
                    ELSE 0.0
                END
            ) * 100,
            2
        ) AS same_category_pct,

        ROUND(
            AVG(
                CASE
                    WHEN overlapping_brands > 0 THEN 1.0
                    ELSE 0.0
                END
            ) * 100,
            2
        ) AS same_brand_pct,

        ROUND(
            AVG(next_month_distinct_products),
            2
        ) AS avg_next_month_products,

        ROUND(
            AVG(next_month_distinct_categories),
            2
        ) AS avg_next_month_categories,

        ROUND(
            AVG(next_month_distinct_brands),
            2
        ) AS avg_next_month_brands

    FROM potential_loyal_affinity

    WHERE return_status = 'Returned'

    GROUP BY snapshot_month

    ORDER BY snapshot_month
""").show()

# --------------------------------------------------
# 16. VALIDATION
# --------------------------------------------------

print("\nVALIDATION\n")

con.sql("""
    SELECT
        COUNT(*) AS total_transitions,

        COUNT(
            DISTINCT CAST(user_id AS VARCHAR)
            || '|'
            || CAST(snapshot_month AS VARCHAR)
        ) AS unique_customer_months,

        COUNT(*) FILTER (
            WHERE previous_session_products IS NULL
        ) AS missing_previous_session_product_count,

        COUNT(*) FILTER (
            WHERE previous_session_categories IS NULL
        ) AS missing_previous_session_category_count,

        COUNT(*) FILTER (
            WHERE previous_session_brands IS NULL
        ) AS missing_previous_session_brand_count,

        COUNT(*) FILTER (
            WHERE overlapping_products > previous_session_products
        ) AS invalid_product_overlap,

        COUNT(*) FILTER (
            WHERE overlapping_categories > previous_session_categories
        ) AS invalid_category_overlap,

        COUNT(*) FILTER (
            WHERE overlapping_brands > previous_session_brands
        ) AS invalid_brand_overlap,

        COUNT(*) FILTER (
            WHERE return_status = 'Returned'
              AND next_month_distinct_products = 0
        ) AS returned_without_next_month_products,

        COUNT(*) FILTER (
            WHERE return_status = 'Did not return'
              AND next_month_distinct_products > 0
        ) AS non_returners_with_next_month_products

    FROM potential_loyal_affinity
""").show()

# --------------------------------------------------
# 17. SAVE OUTPUT
# --------------------------------------------------

print("\nSaving affinity analysis...")

con.execute("""
    COPY potential_loyal_affinity

    TO 'data/processed/rfm_potential_loyal_affinity.parquet'

    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

print(
    "Saved: data/processed/rfm_potential_loyal_affinity.parquet"
)

con.close()
