
import duckdb

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

query = """
WITH product_sessions AS (
    SELECT
        user_id,
        user_session,
        product_id,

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

    GROUP BY
        user_id,
        user_session,
        product_id
),

classified AS (
    SELECT
        *,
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
        END AS period

    FROM product_sessions
)

SELECT
    period,

    COUNT(*) FILTER (
        WHERE first_view IS NOT NULL
    ) AS viewed_product_sessions,

    COUNT(*) FILTER (
        WHERE first_view IS NOT NULL
          AND first_cart >= first_view
    ) AS carted_after_view,

    COUNT(*) FILTER (
        WHERE first_view IS NOT NULL
          AND first_cart >= first_view
          AND first_purchase >= first_cart
    ) AS purchased_after_cart,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE first_view IS NOT NULL
              AND first_cart >= first_view
        )
        / NULLIF(COUNT(*) FILTER (
            WHERE first_view IS NOT NULL
        ), 0),
        2
    ) AS view_to_cart_pct,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE first_view IS NOT NULL
              AND first_cart >= first_view
              AND first_purchase >= first_cart
        )
        / NULLIF(COUNT(*) FILTER (
            WHERE first_view IS NOT NULL
              AND first_cart >= first_view
        ), 0),
        2
    ) AS cart_to_purchase_pct,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE first_view IS NOT NULL
              AND first_cart >= first_view
              AND first_purchase >= first_cart
        )
        / NULLIF(COUNT(*) FILTER (
            WHERE first_view IS NOT NULL
        ), 0),
        2
    ) AS view_to_purchase_pct

FROM classified

WHERE period IS NOT NULL

GROUP BY period

ORDER BY MIN(CAST(first_view AS DATE));
"""

result = con.execute(query).df()

print(result.to_string(index=False))

con.close()
