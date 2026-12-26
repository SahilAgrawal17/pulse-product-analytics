
from pathlib import Path
import duckdb

DATA_DIR = Path("data/raw")

con = duckdb.connect()

# Inspect one regular CSV and one compressed CSV
sample_files = [
    DATA_DIR / "2019-Oct.csv",
    DATA_DIR / "2019-Dec.csv.gz",
]

for file in sample_files:
    print("\n" + "=" * 70)
    print(f"FILE: {file.name}")
    print("=" * 70)

    path = file.as_posix().replace("'", "''")

    # Infer column names and data types
    schema = con.execute(
        f"""
        DESCRIBE
        SELECT *
        FROM read_csv_auto('{path}', sample_size=20000)
        """
    ).df()

    print("\nSCHEMA:")
    print(schema.to_string(index=False))

    # Read only five sample records
    sample = con.execute(
        f"""
        SELECT *
        FROM read_csv_auto('{path}', sample_size=20000)
        LIMIT 5
        """
    ).df()

    print("\nSAMPLE RECORDS:")
    print(sample.to_string(index=False))

con.close()
