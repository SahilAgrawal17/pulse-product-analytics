import csv
import gzip
from pathlib import Path

DATA_DIR = Path("data/raw")

files = sorted(
    file for file in DATA_DIR.iterdir()
    if file.suffix in [".csv", ".gz"]
)

print(f"Found {len(files)} data files\n")

for file in files:
    print("=" * 60)
    print(f"File: {file.name}")

    # Open regular CSV or compressed CSV
    opener = gzip.open if file.suffix == ".gz" else open

    with opener(file, "rt", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        headers = next(reader)

    print(f"Number of columns: {len(headers)}")
    print("Columns:", headers)
