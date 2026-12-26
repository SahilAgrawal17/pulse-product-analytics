
import duckdb

con = duckdb.connect()
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

query = """
WITH session_start AS (
    SELECT
        user_id,
        user_session,
        MIN(event_time) AS session_start
    FROM read_parquet('data/processed/*.parquet')
    GROUP BY user_id, user_session
),

category_events AS (
    SELECT
        e.user_id,
        e.user_session,
        e.category_id,
        s.session_start,

        MIN(e.event_time) FILTER (
            WHERE e.event_type = 'view'
        ) AS first_view,

        MIN(e.event_time) FILTER (
            WHERE e.event_type = 'cart'
        ) AS first_cart,

        MIN(e.event_time) FILTER (
            WHERE e.event_type = 'purchase'
        ) AS first_purchase

    FROM read_parquet('data/processed/*.parquet') e

    JOIN session_start s
        ON e.user_id = s.user_id
        AND e.user_session = s.user_session

    WHERE s.session_start >= TIMESTAMP '2019-10-01'
      AND s.session_start < TIMESTAMP '2019-11-01'

    GROUP BY
        e.user_id,
        e.user_session,
        e.category_id,
        s.session_start
),

funnel AS (
    SELECT
        category_id,

        CASE
            WHEN CAST(session_start AS DATE)
                BETWEEN DATE '2019-10-01' AND DATE '2019-10-03'
                THEN 'Oct 1-3'

            WHEN CAST(session_start AS DATE)
                BETWEEN DATE '2019-10-04' AND DATE '2019-10-06'
                THEN 'Oct 4-6'

            WHEN CAST(session_start AS DATE)
                BETWEEN DATE '2019-10-07' AND DATE '2019-10-13'
                THEN 'Oct 7-13'

            WHEN CAST(session_start AS DATE)
                BETWEEN DATE '2019-10-14' AND DATE '2019-10-27'
                THEN 'Oct 14-27'

            ELSE 'Oct 28-31'
        END AS period,

        first_view IS NOT NULL AS viewed,

        first_view IS NOT NULL
        AND first_cart >= first_view AS added_to_cart,

        first_view IS NOT NULL
        AND first_cart >= first_view
        AND first_purchase >= first_cart AS purchased

    FROM category_events
),

top_categories AS (
    SELECT
        category_id
    FROM funnel
    WHERE viewed
    GROUP BY category_id
    ORDER BY COUNT(*) DESC
    LIMIT 15
),

period_totals AS (
    SELECT
        period,
        COUNT(*) FILTER (WHERE viewed) AS total_category_views
    FROM funnel
    GROUP BY period
)

SELECT
    f.period,
    f.category_id,

    COUNT(*) FILTER (WHERE f.viewed) AS view_sessions,

    COUNT(*) FILTER (WHERE f.added_to_cart) AS cart_sessions,

    COUNT(*) FILTER (WHERE f.purchased) AS purchase_sessions,

    ROUND(
        100.0 * COUNT(*) FILTER (WHERE f.added_to_cart)
        / NULLIF(COUNT(*) FILTER (WHERE f.viewed), 0), 2
    ) AS view_to_cart_pct,

    ROUND(
        100.0 * COUNT(*) FILTER (WHERE f.purchased)
        / NULLIF(COUNT(*) FILTER (WHERE f.viewed), 0), 2
    ) AS view_to_purchase_pct,

    ROUND(
        100.0 * COUNT(*) FILTER (WHERE f.viewed)
        / NULLIF(t.total_category_views, 0), 2
    ) AS category_view_share_pct

FROM funnel f

JOIN top_categories tc
    ON f.category_id = tc.category_id

JOIN period_totals t
    ON f.period = t.period

GROUP BY f.period, f.category_id, t.total_category_views
ORDER BY f.period, view_sessions DESC;
"""

result = con.execute(query).df()
print(result.to_string(index=False))

con.close()
