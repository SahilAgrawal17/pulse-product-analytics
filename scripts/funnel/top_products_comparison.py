import duckdb

con = duckdb.connect()
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

query = """
WITH product_events AS (
    SELECT
        user_id,
        user_session,
        product_id,
        MIN(event_time) AS first_product_event,

        MIN(event_time) FILTER (
            WHERE event_type = 'view'
        ) AS first_view,

        MIN(event_time) FILTER (
            WHERE event_type = 'cart'
        ) AS first_cart,

        MIN(event_time) FILTER (
            WHERE event_type = 'purchase'
        ) AS first_purchase,

        AVG(price) FILTER (
            WHERE event_type = 'view' AND price > 0
        ) AS avg_view_price

    FROM read_parquet('data/processed/*.parquet')

    WHERE category_id = 2053013555631882655
      AND event_time >= TIMESTAMP '2019-10-01'
      AND event_time < TIMESTAMP '2019-11-01'

    GROUP BY user_id, user_session, product_id
),

funnel AS (
    SELECT
        CASE
            WHEN CAST(first_product_event AS DATE)
                BETWEEN DATE '2019-10-01' AND DATE '2019-10-03'
                THEN 'Oct 1-3'
            WHEN CAST(first_product_event AS DATE)
                BETWEEN DATE '2019-10-04' AND DATE '2019-10-06'
                THEN 'Oct 4-6'
            WHEN CAST(first_product_event AS DATE)
                BETWEEN DATE '2019-10-07' AND DATE '2019-10-13'
                THEN 'Oct 7-13'
            WHEN CAST(first_product_event AS DATE)
                BETWEEN DATE '2019-10-14' AND DATE '2019-10-27'
                THEN 'Oct 14-27'
            WHEN CAST(first_product_event AS DATE)
                BETWEEN DATE '2019-10-28' AND DATE '2019-10-31'
                THEN 'Oct 28-31'
        END AS period,

        product_id,
        avg_view_price,
        first_view IS NOT NULL AS viewed,

        first_view IS NOT NULL
            AND first_cart >= first_view AS added_to_cart,

        first_view IS NOT NULL
            AND first_cart >= first_view
            AND first_purchase >= first_cart AS purchased

    FROM product_events
),

top_products AS (
    SELECT product_id
    FROM funnel
    WHERE viewed
    GROUP BY product_id
    ORDER BY COUNT(*) DESC
    LIMIT 15
)

SELECT
    period,
    product_id,

    COUNT(*) FILTER (WHERE viewed) AS view_sessions,

    COUNT(*) FILTER (WHERE added_to_cart) AS cart_sessions,

    COUNT(*) FILTER (WHERE purchased) AS purchase_sessions,

    ROUND(
        100.0 * COUNT(*) FILTER (WHERE added_to_cart)
        / NULLIF(COUNT(*) FILTER (WHERE viewed), 0), 2
    ) AS view_to_cart_pct,

    ROUND(AVG(avg_view_price), 2) AS avg_view_price

FROM funnel

WHERE period IS NOT NULL
  AND product_id IN (SELECT product_id FROM top_products)

GROUP BY period, product_id
ORDER BY product_id, period;
"""

result = con.execute(query).df()
print(result.to_string(index=False))

con.close()