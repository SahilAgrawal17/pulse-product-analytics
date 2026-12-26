
import duckdb

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")


# --------------------------------------------------
# 1. SELECT TOP MONETARY CUSTOMERS
# --------------------------------------------------

con.execute("""
    CREATE OR REPLACE TEMP TABLE top_customers AS

    SELECT
        user_id,
        frequency,
        monetary,
        recency

    FROM read_parquet('data/processed/customer_rfm.parquet')

    ORDER BY monetary DESC

    LIMIT 20
""")


# --------------------------------------------------
# 2. CATEGORY-LEVEL PURCHASE PROFILE
# --------------------------------------------------

print("\nTOP CUSTOMERS: CATEGORY PROFILE")

category_profile = con.execute("""
    SELECT
        p.user_id,

        COALESCE(p.category_code, 'Unknown') AS category,

        COUNT(*) AS purchase_events,

        COUNT(DISTINCT p.user_session) AS purchase_sessions,

        ROUND(SUM(p.price), 2) AS monetary

    FROM read_parquet('data/processed/20*.parquet') p

    INNER JOIN top_customers t
        ON p.user_id = t.user_id

    WHERE p.event_type = 'purchase'

    GROUP BY
        p.user_id,
        COALESCE(p.category_code, 'Unknown')

    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY p.user_id
        ORDER BY SUM(p.price) DESC
    ) <= 3

    ORDER BY
        p.user_id,
        monetary DESC

""").df()

print(category_profile.to_string(index=False))


# --------------------------------------------------
# 3. BRAND-LEVEL PURCHASE PROFILE
# --------------------------------------------------

print("\nTOP CUSTOMERS: BRAND PROFILE")

brand_profile = con.execute("""
    SELECT
        p.user_id,

        COALESCE(p.brand, 'Unknown') AS brand,

        COUNT(*) AS purchase_events,

        ROUND(SUM(p.price), 2) AS monetary

    FROM read_parquet('data/processed/20*.parquet') p

    INNER JOIN top_customers t
        ON p.user_id = t.user_id

    WHERE p.event_type = 'purchase'

    GROUP BY
        p.user_id,
        COALESCE(p.brand, 'Unknown')

    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY p.user_id
        ORDER BY SUM(p.price) DESC
    ) <= 3

    ORDER BY
        p.user_id,
        monetary DESC

""").df()

print(brand_profile.to_string(index=False))


con.close()
