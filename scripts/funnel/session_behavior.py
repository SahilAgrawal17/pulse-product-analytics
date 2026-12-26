
import duckdb

con = duckdb.connect()
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

query = """
WITH session_product AS (
    SELECT
        user_id,
        user_session,
        product_id,

        COUNT(*) FILTER (
            WHERE event_type = 'view'
        ) AS view_events,

        MIN(event_time) FILTER (
            WHERE event_type = 'view'
        ) AS first_view,

        MIN(event_time) FILTER (
            WHERE event_type = 'cart'
        ) AS first_cart,

        MIN(event_time) FILTER (
            WHERE event_type = 'purchase'
        ) AS first_purchase

    FROM read_parquet('data/processed/*.parquet')

    WHERE source_month = '2019-10'

    GROUP BY user_id, user_session, product_id
),

session_summary AS (
    SELECT
        user_id,
        user_session,

        MIN(first_view) AS first_view,
        MIN(first_cart) AS first_cart,
        MIN(first_purchase) AS first_purchase,

        SUM(view_events) AS total_view_events,

        COUNT(*) FILTER (
            WHERE view_events > 0
        ) AS distinct_products_viewed,

        COUNT(*) FILTER (
            WHERE view_events > 1
        ) AS products_viewed_multiple_times

    FROM session_product

    GROUP BY user_id, user_session
),

session_metrics AS (
    SELECT
        CASE
            WHEN CAST(first_view AS DATE)
                BETWEEN DATE '2019-10-01' AND DATE '2019-10-03'
                THEN 'Oct 1-3'
            WHEN CAST(first_view AS DATE)
                BETWEEN DATE '2019-10-04' AND DATE '2019-10-06'
                THEN 'Oct 4-6'
            WHEN CAST(first_view AS DATE)
                BETWEEN DATE '2019-10-07' AND DATE '2019-10-13'
                THEN 'Oct 7-13'
            WHEN CAST(first_view AS DATE)
                BETWEEN DATE '2019-10-14' AND DATE '2019-10-27'
                THEN 'Oct 14-27'
            WHEN CAST(first_view AS DATE)
                BETWEEN DATE '2019-10-28' AND DATE '2019-10-31'
                THEN 'Oct 28-31'
        END AS period,

        total_view_events,
        distinct_products_viewed,
        products_viewed_multiple_times,

        first_view IS NOT NULL AS viewed,

        first_view IS NOT NULL
        AND first_cart >= first_view AS added_to_cart,

        first_view IS NOT NULL
        AND first_cart >= first_view
        AND first_purchase >= first_cart AS purchased,

        CASE
            WHEN first_view IS NOT NULL
             AND first_cart >= first_view
            THEN DATE_DIFF('second', first_view, first_cart)
        END AS seconds_to_cart

    FROM session_summary
)

SELECT
    period,

    COUNT(*) FILTER (WHERE viewed) AS view_sessions,

    ROUND(
        AVG(distinct_products_viewed) FILTER (WHERE viewed), 2
    ) AS avg_distinct_products_viewed,

    ROUND(
        MEDIAN(distinct_products_viewed) FILTER (WHERE viewed), 2
    ) AS median_distinct_products_viewed,

    ROUND(
        AVG(total_view_events) FILTER (WHERE viewed), 2
    ) AS avg_view_events,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE products_viewed_multiple_times > 0
        ) / NULLIF(COUNT(*) FILTER (WHERE viewed), 0), 2
    ) AS repeat_view_session_pct,

    COUNT(*) FILTER (WHERE added_to_cart) AS cart_sessions,

    ROUND(
        100.0 * COUNT(*) FILTER (WHERE added_to_cart)
        / NULLIF(COUNT(*) FILTER (WHERE viewed), 0), 2
    ) AS view_to_cart_pct,

    ROUND(
        AVG(seconds_to_cart) FILTER (WHERE added_to_cart), 2
    ) AS avg_seconds_to_cart,

    ROUND(
        MEDIAN(seconds_to_cart) FILTER (WHERE added_to_cart), 2
    ) AS median_seconds_to_cart

FROM session_metrics

WHERE period IS NOT NULL

GROUP BY period

ORDER BY
    CASE period
        WHEN 'Oct 1-3' THEN 1
        WHEN 'Oct 4-6' THEN 2
        WHEN 'Oct 7-13' THEN 3
        WHEN 'Oct 14-27' THEN 4
        WHEN 'Oct 28-31' THEN 5
    END;
"""

result = con.execute(query).df()
print(result.to_string(index=False))

con.close()
