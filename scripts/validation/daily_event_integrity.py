
import duckdb

con = duckdb.connect()
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

query = """
WITH daily_events AS (
    SELECT
        CAST(event_time AS DATE) AS event_date,

        COUNT(*) FILTER (
            WHERE event_type = 'view'
        ) AS view_events,

        COUNT(*) FILTER (
            WHERE event_type = 'cart'
        ) AS cart_events,

        COUNT(*) FILTER (
            WHERE event_type = 'purchase'
        ) AS purchase_events,

        COUNT(DISTINCT user_id) AS active_users

    FROM read_parquet('data/processed/*.parquet')

    WHERE source_month = '2019-10'

    GROUP BY CAST(event_time AS DATE)
),

session_events AS (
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

    WHERE source_month = '2019-10'

    GROUP BY user_id, user_session
),

daily_sessions AS (
    SELECT
        CAST(session_start AS DATE) AS session_date,

        COUNT(*) FILTER (
            WHERE first_view IS NOT NULL
        ) AS view_sessions,

        COUNT(*) FILTER (
            WHERE first_view IS NOT NULL
              AND first_cart >= first_view
        ) AS cart_sessions,

        COUNT(*) FILTER (
            WHERE first_view IS NOT NULL
              AND first_cart >= first_view
              AND first_purchase >= first_cart
        ) AS purchase_sessions,

        COUNT(*) FILTER (
            WHERE first_cart IS NOT NULL
              AND (
                  first_view IS NULL
                  OR first_cart < first_view
              )
        ) AS carts_without_prior_view,

        COUNT(*) FILTER (
            WHERE first_purchase IS NOT NULL
              AND (
                  first_view IS NULL
                  OR first_cart IS NULL
                  OR first_cart < first_view
                  OR first_purchase < first_cart
              )
        ) AS purchases_without_valid_funnel

    FROM session_events

    GROUP BY CAST(session_start AS DATE)
)

SELECT
    e.event_date,

    e.active_users,

    e.view_events,
    e.cart_events,
    e.purchase_events,

    s.view_sessions,
    s.cart_sessions,
    s.purchase_sessions,

    ROUND(
        100.0 * s.cart_sessions
        / NULLIF(s.view_sessions, 0), 2
    ) AS view_to_cart_pct,

    s.carts_without_prior_view,
    s.purchases_without_valid_funnel

FROM daily_events e

LEFT JOIN daily_sessions s
    ON e.event_date = s.session_date

ORDER BY e.event_date;
"""

result = con.execute(query).df()
print(result.to_string(index=False))

con.close()
