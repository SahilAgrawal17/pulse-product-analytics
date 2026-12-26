
import duckdb

con = duckdb.connect()
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

query = """
WITH sessions AS (
    SELECT
        user_id,
        user_session,

        MIN(event_time) FILTER (
            WHERE event_type = 'view'
        ) AS first_view,

        MIN(event_time) FILTER (
            WHERE event_type = 'cart'
        ) AS first_cart

    FROM read_parquet('data/processed/*.parquet')

    WHERE source_month = '2019-10'

    GROUP BY user_id, user_session
),

classified AS (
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

        EXTRACT(HOUR FROM first_view) AS hour,

        first_view IS NOT NULL
        AND first_cart >= first_view AS added_to_cart

    FROM sessions
    WHERE first_view IS NOT NULL
)

SELECT
    period,
    hour,

    COUNT(*) AS view_sessions,

    COUNT(*) FILTER (
        WHERE added_to_cart
    ) AS cart_sessions,

    ROUND(
        100.0 * COUNT(*) FILTER (WHERE added_to_cart)
        / NULLIF(COUNT(*), 0),
        2
    ) AS view_to_cart_pct

FROM classified

WHERE period IS NOT NULL

GROUP BY period, hour

ORDER BY
    CASE period
        WHEN 'Oct 1-3' THEN 1
        WHEN 'Oct 4-6' THEN 2
        WHEN 'Oct 7-13' THEN 3
        WHEN 'Oct 14-27' THEN 4
        WHEN 'Oct 28-31' THEN 5
    END,
    hour;
"""

result = con.execute(query).df()
print(result.to_string(index=False))

con.close()
