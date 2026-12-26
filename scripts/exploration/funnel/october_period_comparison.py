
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
        CASE
            WHEN CAST(session_start AS DATE)
                BETWEEN DATE '2019-10-01' AND DATE '2019-10-03'
                THEN '01: Oct 1-3'

            WHEN CAST(session_start AS DATE)
                BETWEEN DATE '2019-10-04' AND DATE '2019-10-06'
                THEN '02: Oct 4-6'

            WHEN CAST(session_start AS DATE)
                BETWEEN DATE '2019-10-07' AND DATE '2019-10-13'
                THEN '03: Oct 7-13'

            WHEN CAST(session_start AS DATE)
                BETWEEN DATE '2019-10-14' AND DATE '2019-10-27'
                THEN '04: Oct 14-27'

            WHEN CAST(session_start AS DATE)
                BETWEEN DATE '2019-10-28' AND DATE '2019-10-31'
                THEN '05: Oct 28-31'
        END AS period,

        first_view IS NOT NULL AS viewed,

        first_view IS NOT NULL
        AND first_cart >= first_view AS added_to_cart,

        first_view IS NOT NULL
        AND first_cart >= first_view
        AND first_purchase >= first_cart AS purchased

    FROM session_events
    WHERE session_start >= TIMESTAMP '2019-10-01'
      AND session_start < TIMESTAMP '2019-11-01'
)

SELECT
    period,
    COUNT(*) AS total_sessions,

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
WHERE period IS NOT NULL
GROUP BY period
ORDER BY period;
"""

result = con.execute(query).df()
print(result.to_string(index=False))

con.close()
