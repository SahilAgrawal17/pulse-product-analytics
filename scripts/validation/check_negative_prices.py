
from pathlib import Path
import duckdb

DATA_DIR = Path("data/raw")
con = duckdb.connect()

for file in sorted(DATA_DIR.glob("*.csv*")):
    path = file.resolve().as_posix().replace("'", "''")

    query = f"""
        SELECT
            COUNT(*) FILTER (
                WHERE TRY_CAST(price AS DOUBLE) < 0
            ) AS negative_price_count,

            MIN(TRY_CAST(price AS DOUBLE)) AS minimum_price,

            COUNT(*) FILTER (
                WHERE TRY_CAST(price AS DOUBLE) IS NULL
            ) AS unparseable_prices

        FROM read_csv_auto('{path}', sample_size=20000)
    """

    result = con.execute(query).fetchone()

    print(
        f"{file.name}: "
        f"negative={result[0]}, "
        f"minimum={result[1]}, "
        f"unparseable={result[2]}"
    )

con.close()
