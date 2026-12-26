
from pathlib import Path
import duckdb

DATA_DIR = Path("data/raw")

files = sorted(
    file for file in DATA_DIR.iterdir()
    if file.name.endswith((".csv", ".csv.gz"))
)

con = duckdb.connect()

# Limit DuckDB's memory use so it doesn't compete
# unnecessarily with other applications.
con.execute("SET memory_limit = '8GB'")

for file in files:
    print("\n" + "=" * 75)
    print(f"MONTHLY FILE: {file.name}")
    print("=" * 75)

    path = file.resolve().as_posix().replace("'", "''")

    query = f"""
        SELECT
            GROUPING(event_type) AS is_total,
            event_type,
            COUNT(*) AS total_records,

            COUNT(*) FILTER (
                WHERE event_time IS NULL
            ) AS missing_event_time,

            COUNT(*) FILTER (
                WHERE event_type IS NULL
            ) AS missing_event_type,

            COUNT(*) FILTER (
                WHERE product_id IS NULL
            ) AS missing_product_id,

            COUNT(*) FILTER (
                WHERE category_id IS NULL
            ) AS missing_category_id,

            COUNT(*) FILTER (
                WHERE category_code IS NULL
            ) AS missing_category_code,

            COUNT(*) FILTER (
                WHERE brand IS NULL
            ) AS missing_brand,

            COUNT(*) FILTER (
                WHERE price IS NULL
            ) AS missing_price,

            COUNT(*) FILTER (
                WHERE user_id IS NULL
            ) AS missing_user_id,

            COUNT(*) FILTER (
                WHERE user_session IS NULL
            ) AS missing_user_session,

            COUNT(*) FILTER (
                WHERE price < 0
            ) AS negative_prices,

            MIN(event_time) AS first_event,
            MAX(event_time) AS last_event,

            APPROX_COUNT_DISTINCT(user_id) AS approx_unique_users,
            APPROX_COUNT_DISTINCT(user_session) AS approx_unique_sessions

        FROM read_csv_auto('{path}', sample_size=20000)

        GROUP BY GROUPING SETS (
            (event_type),
            ()
        )

        ORDER BY is_total DESC, event_type
    """

    result = con.execute(query).fetchdf()

    # The first row is the overall monthly summary.
    total = result[result["is_total"] == 1]
    event_counts = result[result["is_total"] == 0]

    print("\nMONTHLY SUMMARY:")
    print(total.to_string(index=False))

    print("\nEVENT TYPE DISTRIBUTION:")
    print(
        event_counts[["event_type", "total_records"]]
        .to_string(index=False)
    )

con.close()
print("\nProfiling completed.")
