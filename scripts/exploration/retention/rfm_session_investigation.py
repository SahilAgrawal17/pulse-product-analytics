
import duckdb

con = duckdb.connect()
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

# 1. How long do purchase sessions last?
session_duration = con.execute("""
    SELECT
        COUNT(*) AS purchase_sessions,
        COUNT(*) FILTER (
            WHERE DATE_DIFF('day', first_purchase, last_purchase) = 0
        ) AS same_day_sessions,
        COUNT(*) FILTER (
            WHERE DATE_DIFF('day', first_purchase, last_purchase) > 0
        ) AS multi_day_sessions,
        MAX(DATE_DIFF('day', first_purchase, last_purchase))
            AS maximum_duration_days,
        APPROX_QUANTILE(
            DATE_DIFF('day', first_purchase, last_purchase), 0.50
        ) AS median_duration_days,
        APPROX_QUANTILE(
            DATE_DIFF('day', first_purchase, last_purchase), 0.90
        ) AS p90_duration_days
    FROM (
        SELECT
            user_id,
            user_session,
            MIN(event_time) AS first_purchase,
            MAX(event_time) AS last_purchase
        FROM read_parquet('data/processed/20*.parquet')
        WHERE event_type = 'purchase'
          AND user_session IS NOT NULL
        GROUP BY user_id, user_session
    )
""").df()

print("\nPURCHASE SESSION DURATION")
print(session_duration.to_string(index=False))


# 2. How many sessions span multiple calendar months?
session_months = con.execute("""
    WITH sessions AS (
        SELECT
            user_id,
            user_session,
            COUNT(DISTINCT DATE_TRUNC('month', event_time))
                AS active_months,
            MIN(event_time) AS first_event,
            MAX(event_time) AS last_event
        FROM read_parquet('data/processed/20*.parquet')
        WHERE event_type = 'purchase'
          AND user_session IS NOT NULL
        GROUP BY user_id, user_session
    )
    SELECT
        COUNT(*) AS total_sessions,
        COUNT(*) FILTER (WHERE active_months > 1)
            AS sessions_spanning_months,
        MAX(active_months) AS maximum_active_months,
        COUNT(*) FILTER (
            WHERE DATE_DIFF('day', first_event, last_event) > 7
        ) AS sessions_longer_than_7_days
    FROM sessions
""").df()

print("\nSESSION REUSE ACROSS MONTHS")
print(session_months.to_string(index=False))


# 3. Are exact duplicate records present within or across source files?
duplicate_sources = con.execute("""
    WITH records AS (
        SELECT
            user_id,
            user_session,
            product_id,
            event_time,
            price,
            category_code,
            brand,
            COUNT(*) AS occurrences,
            COUNT(DISTINCT source_month) AS source_months
        FROM read_parquet('data/processed/20*.parquet')
        WHERE event_type = 'purchase'
        GROUP BY
            user_id, user_session, product_id,
            event_time, price, category_code, brand
        HAVING COUNT(*) > 1
    )
    SELECT
        COUNT(*) AS duplicate_groups,
        SUM(occurrences - 1) AS excess_rows,
        COUNT(*) FILTER (WHERE source_months > 1)
            AS groups_across_source_months,
        SUM(occurrences - 1) FILTER (WHERE source_months > 1)
            AS excess_rows_across_source_months
    FROM records
""").df()

print("\nDUPLICATE SOURCE INVESTIGATION")
print(duplicate_sources.to_string(index=False))

con.close()
