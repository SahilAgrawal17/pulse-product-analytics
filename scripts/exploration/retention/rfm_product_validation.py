
import duckdb

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")


# --------------------------------------------------
# 1. SELECT TOP 20 MONETARY CUSTOMERS
# --------------------------------------------------

con.execute("""
    CREATE OR REPLACE TEMP TABLE top_customers AS

    SELECT user_id

    FROM read_parquet('data/processed/customer_rfm.parquet')

    ORDER BY monetary DESC

    LIMIT 20
""")


# --------------------------------------------------
# 2. PRODUCT-LEVEL PURCHASE PROFILE
# --------------------------------------------------

print("\nTOP CUSTOMERS: PRODUCT-LEVEL PROFILE")

product_profile = con.execute("""
    SELECT
        p.user_id,
        p.product_id,

        COALESCE(p.category_code, 'Unknown') AS category,
        COALESCE(p.brand, 'Unknown') AS brand,

        COUNT(*) AS purchase_events,

        COUNT(DISTINCT p.user_session) AS purchase_sessions,

        ROUND(SUM(p.price), 2) AS monetary,

        ROUND(AVG(p.price), 2) AS avg_price

    FROM read_parquet('data/processed/20*.parquet') p

    INNER JOIN top_customers t
        ON p.user_id = t.user_id

    WHERE p.event_type = 'purchase'

    GROUP BY
        p.user_id,
        p.product_id,
        COALESCE(p.category_code, 'Unknown'),
        COALESCE(p.brand, 'Unknown')

    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY p.user_id
        ORDER BY SUM(p.price) DESC
    ) <= 5

    ORDER BY
        p.user_id,
        monetary DESC

""").df()

print(product_profile.to_string(index=False))


# --------------------------------------------------
# 3. PRODUCT CATEGORY AND BRAND CONSISTENCY
# --------------------------------------------------

print("\nPRODUCT CATEGORY-BRAND CONSISTENCY")

product_consistency = con.execute("""
    SELECT
        product_id,

        COUNT(DISTINCT category_code) AS category_count,

        COUNT(DISTINCT brand) AS brand_count,

        COUNT(*) AS purchase_events,

        STRING_AGG(
            DISTINCT COALESCE(category_code, 'Unknown'),
            ', '
        ) AS categories,

        STRING_AGG(
            DISTINCT COALESCE(brand, 'Unknown'),
            ', '
        ) AS brands

    FROM read_parquet('data/processed/20*.parquet')

    WHERE event_type = 'purchase'

    GROUP BY product_id

    HAVING
        COUNT(DISTINCT category_code) > 1
        OR COUNT(DISTINCT brand) > 1

    ORDER BY purchase_events DESC

    LIMIT 20

""").df()

print(product_consistency.to_string(index=False))


# --------------------------------------------------
# 4. REPEATED PRODUCT PURCHASE EVENTS IN SESSIONS
# --------------------------------------------------

print("\nREPEATED PRODUCT EVENTS WITHIN SESSIONS")

repeated_products = con.execute("""
    SELECT
        user_id,
        user_session,
        product_id,

        COUNT(*) AS purchase_events,

        ROUND(SUM(price), 2) AS total_value

    FROM read_parquet('data/processed/20*.parquet')

    WHERE
        event_type = 'purchase'
        AND user_session IS NOT NULL

    GROUP BY
        user_id,
        user_session,
        product_id

    HAVING COUNT(*) > 1

    ORDER BY purchase_events DESC

    LIMIT 20

""").df()

print(repeated_products.to_string(index=False))


con.close()
