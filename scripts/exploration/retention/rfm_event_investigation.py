
import duckdb

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")


# --------------------------------------------------
# 1. INSPECT REPEATED PURCHASE EVENTS
# --------------------------------------------------

print("\nREPEATED PURCHASE EVENT INVESTIGATION")

repeated_events = con.execute("""
    WITH repeated_sessions AS (

        SELECT
            user_id,
            user_session,
            product_id,
            COUNT(*) AS event_count

        FROM read_parquet('data/processed/20*.parquet')

        WHERE event_type = 'purchase'
          AND user_session IS NOT NULL

        GROUP BY
            user_id,
            user_session,
            product_id

        HAVING COUNT(*) >= 30

        ORDER BY event_count DESC

        LIMIT 20
    )

    SELECT
        p.user_id,
        p.user_session,
        p.product_id,
        p.event_time,
        p.price,
        p.category_code,
        p.brand

    FROM read_parquet('data/processed/20*.parquet') p

    INNER JOIN repeated_sessions r
        ON p.user_id = r.user_id
        AND p.user_session = r.user_session
        AND p.product_id = r.product_id

    WHERE p.event_type = 'purchase'

    ORDER BY
        p.user_id,
        p.product_id,
        p.event_time

    LIMIT 200

""").df()

print(repeated_events.to_string(index=False))


# --------------------------------------------------
# 2. CHECK EXACT DUPLICATE PURCHASE RECORDS
# --------------------------------------------------

print("\nEXACT DUPLICATE PURCHASE RECORD CHECK")

duplicates = con.execute("""
    WITH purchase_records AS (

        SELECT
            user_id,
            user_session,
            product_id,
            event_time,
            price,
            category_code,
            brand,

            COUNT(*) AS occurrences

        FROM read_parquet('data/processed/20*.parquet')

        WHERE event_type = 'purchase'

        GROUP BY
            user_id,
            user_session,
            product_id,
            event_time,
            price,
            category_code,
            brand

    )

    SELECT
        COUNT(*) FILTER (
            WHERE occurrences > 1
        ) AS duplicated_record_groups,

        SUM(occurrences - 1) FILTER (
            WHERE occurrences > 1
        ) AS excess_duplicate_rows,

        MAX(occurrences) AS maximum_identical_occurrences

    FROM purchase_records

""").df()

print(duplicates.to_string(index=False))


# --------------------------------------------------
# 3. CHECK CATEGORY CONSISTENCY FOR TOP PRODUCTS
# --------------------------------------------------

print("\nCATEGORY CONSISTENCY FOR SELECTED PRODUCTS")

category_check = con.execute("""
    SELECT
        product_id,
        category_code,
        brand,
        COUNT(*) AS purchase_events,
        COUNT(DISTINCT user_id) AS purchasing_customers

    FROM read_parquet('data/processed/20*.parquet')

    WHERE event_type = 'purchase'
      AND product_id IN (
          1005115,
          1005107,
          1004767,
          1004249,
          4804056
      )

    GROUP BY
        product_id,
        category_code,
        brand

    ORDER BY
        product_id,
        purchase_events DESC

""").df()

print(category_check.to_string(index=False))


con.close()
