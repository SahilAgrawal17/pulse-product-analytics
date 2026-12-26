
from pathlib import Path
import duckdb

DATA_DIR = Path("data/raw")

files = sorted(
    file for file in DATA_DIR.iterdir()
    if file.name.endswith((".csv", ".csv.gz"))
)

con = duckdb.connect()
con.execute("SET memory_limit = '8GB'")

for file in files:
    path = file.resolve().as_posix().replace("'", "''")

    print("\n" + "=" * 65)
    print(file.name)
    print("=" * 65)

    # Missing category and brand by event type
    missing_query = f"""
        SELECT
            event_type,
            COUNT(*) AS total_events,
            COUNT(*) FILTER (
                WHERE brand IS NULL
            ) AS missing_brand,
            COUNT(*) FILTER (
                WHERE category_code IS NULL
            ) AS missing_category_code
        FROM read_csv_auto('{path}', sample_size=20000)
        GROUP BY event_type
        ORDER BY event_type
    """

    print("\nMISSING VALUES BY EVENT TYPE:")
    print(con.execute(missing_query).df().to_string(index=False))

    # Inspect negative prices
    negative_query = f"""
        SELECT
            event_time,
            event_type,
            product_id,
            brand,
            price,
            user_id
        FROM read_csv_auto('{path}', sample_size=20000)
        WHERE price < 0
        LIMIT 5
    """

    negative = con.execute(negative_query).df()

    if not negative.empty:
        print("\nNEGATIVE PRICE EXAMPLES:")
        print(negative.to_string(index=False))

con.close()
