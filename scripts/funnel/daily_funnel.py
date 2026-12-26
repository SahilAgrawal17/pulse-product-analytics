
import duckdb

con = duckdb.connect()
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

query = """
WITH session_events AS (
    SELECT
        user_id,
        user_session,

        MIN(event_time) AS session_start,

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
    GROUP BY user_id, user_session
),

funnel AS (
    SELECT
        CAST(session_start AS DATE) AS session_date,

        first_view IS NOT NULL AS viewed,

        first_view IS NOT NULL
        AND first_cart >= first_view AS added_to_cart,

        first_view IS NOT NULL
        AND first_cart >= first_view
        AND first_purchase >= first_cart AS purchased

    FROM session_events
)

SELECT
    session_date,

    COUNT(*) FILTER (WHERE viewed) AS view_sessions,

    COUNT(*) FILTER (WHERE added_to_cart) AS cart_sessions,

    COUNT(*) FILTER (WHERE purchased) AS purchase_sessions,

    ROUND(
        100.0 * COUNT(*) FILTER (WHERE added_to_cart)
        / NULLIF(COUNT(*) FILTER (WHERE viewed), 0), 2
    ) AS view_to_cart_pct,

    ROUND(
        100.0 * COUNT(*) FILTER (WHERE purchased)
        / NULLIF(COUNT(*) FILTER (WHERE viewed), 0), 2
    ) AS view_to_purchase_pct

FROM funnel
WHERE session_date >= DATE '2019-10-01'
  AND session_date < DATE '2019-11-01'

GROUP BY session_date
ORDER BY session_date;
"""

result = con.execute(query).df()
print(result.to_string(index=False))

con.close()
