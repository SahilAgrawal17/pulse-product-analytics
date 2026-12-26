
import duckdb

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

query = """
WITH session_events AS (
    SELECT
        user_id,
        user_session,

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
        *,

        first_view IS NOT NULL AS viewed,

        first_view IS NOT NULL
        AND first_cart >= first_view AS added_to_cart,

        first_view IS NOT NULL
        AND first_cart >= first_view
        AND first_purchase >= first_cart AS purchased

    FROM session_events
)

SELECT
    COUNT(*) AS total_sessions,

    COUNT(*) FILTER (
        WHERE viewed
    ) AS sessions_with_view,

    COUNT(*) FILTER (
        WHERE added_to_cart
    ) AS sessions_with_cart,

    COUNT(*) FILTER (
        WHERE purchased
    ) AS sessions_with_purchase,

    COUNT(*) FILTER (
        WHERE first_cart IS NOT NULL
        AND NOT added_to_cart
    ) AS carts_without_prior_view,

    COUNT(*) FILTER (
        WHERE first_purchase IS NOT NULL
        AND NOT purchased
    ) AS purchases_without_valid_funnel

FROM funnel;
"""

result = con.execute(query).df()

print("\nSESSION-LEVEL FUNNEL")
print(result.to_string(index=False))

con.close()
