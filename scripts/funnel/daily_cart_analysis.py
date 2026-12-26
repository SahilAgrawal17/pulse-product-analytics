
import duckdb

con = duckdb.connect()
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

query = """
SELECT
    CAST(event_time AS DATE) AS event_date,

    COUNT(*) FILTER (
        WHERE event_type = 'cart'
    ) AS cart_events,

    COUNT(DISTINCT (user_id, user_session, product_id))
        FILTER (WHERE event_type = 'cart')
        AS distinct_carted_session_products,

    COUNT(DISTINCT (user_id, user_session))
        FILTER (WHERE event_type = 'cart')
        AS cart_sessions,

    ROUND(
        1.0 * COUNT(*) FILTER (WHERE event_type = 'cart')
        / NULLIF(
            COUNT(DISTINCT (user_id, user_session, product_id))
                FILTER (WHERE event_type = 'cart'),
            0
        ),
        2
    ) AS events_per_carted_product_session,

    COUNT(*) FILTER (
        WHERE event_type = 'purchase'
    ) AS purchase_events,

    COUNT(DISTINCT (user_id, user_session, product_id))
        FILTER (WHERE event_type = 'purchase')
        AS distinct_purchased_session_products,

    COUNT(DISTINCT (user_id, user_session))
        FILTER (WHERE event_type = 'purchase')
        AS purchase_sessions

FROM read_parquet('data/processed/*.parquet')

WHERE source_month = '2019-10'

GROUP BY CAST(event_time AS DATE)

ORDER BY event_date;
"""

result = con.execute(query).df()
print(result.to_string(index=False))

con.close()
