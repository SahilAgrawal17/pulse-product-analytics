
import duckdb

con = duckdb.connect()

parquet_path = "data/processed/*.parquet"

# 1. Overall row count
total = con.execute(f"""
    SELECT COUNT(*)
    FROM read_parquet('{parquet_path}')
""").fetchone()[0]

print(f"Total rows: {total:,}")

# 2. Monthly row counts
monthly = con.execute(f"""
    SELECT
        source_month,
        COUNT(*) AS total_rows,
        COUNT(*) FILTER (WHERE event_type = 'view') AS views,
        COUNT(*) FILTER (WHERE event_type = 'cart') AS carts,
        COUNT(*) FILTER (WHERE event_type = 'purchase') AS purchases
    FROM read_parquet('{parquet_path}')
    GROUP BY source_month
    ORDER BY source_month
""").df()

print("\nMonthly event summary:")
print(monthly.to_string(index=False))

# 3. Overall event distribution
events = con.execute(f"""
    SELECT
        event_type,
        COUNT(*) AS event_count,
        ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS percentage
    FROM read_parquet('{parquet_path}')
    GROUP BY event_type
    ORDER BY event_count DESC
""").df()

print("\nEvent distribution:")
print(events.to_string(index=False))

con.close()
