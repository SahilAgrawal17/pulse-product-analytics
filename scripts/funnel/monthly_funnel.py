
import duckdb
from pathlib import Path

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

data_directory = Path("data/processed")

monthly_files = [
    data_directory / "2019-10.parquet",
    data_directory / "2019-11.parquet",
    data_directory / "2019-12.parquet",
    data_directory / "2020-01.parquet",
    data_directory / "2020-02.parquet",
    data_directory / "2020-03.parquet",
    data_directory / "2020-04.parquet",
]

missing_files = [
    str(file)
    for file in monthly_files
    if not file.exists()
]

if missing_files:
    raise FileNotFoundError(
        f"Missing source files: {missing_files}"
    )

parquet_paths = ", ".join(
    "'" + str(file).replace("\\", "/").replace("'", "''") + "'"
    for file in monthly_files
)

query = f"""
WITH session_events AS (
    SELECT
        source_month,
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

    FROM read_parquet([{parquet_paths}])

    GROUP BY
        source_month,
        user_id,
        user_session
),

funnel AS (
    SELECT
        source_month,

        first_view IS NOT NULL AS viewed,

        first_view IS NOT NULL
        AND first_cart >= first_view AS added_to_cart,

        first_view IS NOT NULL
        AND first_cart >= first_view
        AND first_purchase >= first_cart AS purchased

    FROM session_events
)

SELECT
    source_month,

    COUNT(*) FILTER (
        WHERE viewed
    ) AS view_sessions,

    COUNT(*) FILTER (
        WHERE added_to_cart
    ) AS cart_sessions,

    COUNT(*) FILTER (
        WHERE purchased
    ) AS purchase_sessions,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE added_to_cart
        )
        / NULLIF(
            COUNT(*) FILTER (WHERE viewed),
            0
        ),
        2
    ) AS view_to_cart_pct,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE purchased
        )
        / NULLIF(
            COUNT(*) FILTER (WHERE added_to_cart),
            0
        ),
        2
    ) AS cart_to_purchase_pct,

    ROUND(
        100.0 * COUNT(*) FILTER (
            WHERE purchased
        )
        / NULLIF(
            COUNT(*) FILTER (WHERE viewed),
            0
        ),
        2
    ) AS view_to_purchase_pct

FROM funnel

GROUP BY source_month

ORDER BY source_month;
"""

try:
    result = con.execute(query).df()

    print("\nMONTHLY SESSION-LEVEL FUNNEL")
    print(result.to_string(index=False))

finally:
    con.close()
