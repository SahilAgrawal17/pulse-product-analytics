
from pathlib import Path
from datetime import datetime
import duckdb

RAW_DIR = Path("data/raw")
OUTPUT_DIR = Path("data/processed")
TEMP_DIR = OUTPUT_DIR / "duckdb_temp"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
TEMP_DIR.mkdir(parents=True, exist_ok=True)

# Row counts measured during our earlier profiling
expected_counts = {
    "2019-10": 42_448_764,
    "2019-11": 67_501_979,
    "2019-12": 67_542_878,
    "2020-01": 55_967_041,
    "2020-02": 55_318_565,
    "2020-03": 56_341_241,
    "2020-04": 66_589_268,
}

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")
con.execute("SET preserve_insertion_order = false")

temp_path = TEMP_DIR.resolve().as_posix().replace("'", "''")
con.execute(f"SET temp_directory = '{temp_path}'")

for file in sorted(RAW_DIR.glob("*.csv*")):

    # Convert filename into YYYY-MM
    filename = file.name.replace(".csv.gz", "").replace(".csv", "")
    month = datetime.strptime(filename, "%Y-%b").strftime("%Y-%m")

    output_file = OUTPUT_DIR / f"{month}.parquet"

    if output_file.exists():
        raise FileExistsError(
            f"{output_file} already exists. Inspect it before rerunning."
        )

    print("\n" + "=" * 60)
    print(f"Processing: {file.name}")
    print("=" * 60)

    source_path = file.resolve().as_posix().replace("'", "''")
    output_path = output_file.resolve().as_posix().replace("'", "''")

    # Convert CSV directly into Parquet
    query = f"""
        COPY (
            SELECT
                *,
                '{month}' AS source_month
            FROM read_csv_auto(
                '{source_path}',
                sample_size=20000
            )
        )
        TO '{output_path}'
        (FORMAT PARQUET, COMPRESSION ZSTD)
    """

    con.execute(query)

    # Validate output against previously measured source count
    result = con.execute(f"""
        SELECT
            COUNT(*) AS total_rows,
            COUNT(*) FILTER (WHERE price = 0) AS zero_price_rows
        FROM read_parquet('{output_path}')
    """).fetchone()

    actual_rows, zero_prices = result
    expected_rows = expected_counts[month]

    print(f"Expected rows: {expected_rows:,}")
    print(f"Actual rows:   {actual_rows:,}")
    print(f"Zero-price rows: {zero_prices:,}")
    print(f"Parquet size: {output_file.stat().st_size / (1024**3):.2f} GB")

    if actual_rows != expected_rows:
        raise ValueError(f"Row count mismatch for {month}")

    print("Validation: PASSED")

con.close()

print("\nAll monthly conversions completed.")
