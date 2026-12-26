
import duckdb

# Connect to DuckDB
con = duckdb.connect()

# Configure DuckDB
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")


# Compare active and purchase retention across cohorts
query = """
SELECT
    a.cohort_month,
    a.cohort_users,

    a.retained_users AS m1_active_users,
    a.retention_pct AS m1_active_retention,

    COALESCE(p.purchasing_users, 0) AS m1_purchasing_users,
    COALESCE(p.purchase_retention_pct, 0) AS m1_purchase_retention,

    ROUND(
        100.0 * COALESCE(p.purchasing_users, 0)
        / NULLIF(a.retained_users, 0),
        2
    ) AS m1_active_to_purchase_pct

FROM read_parquet(
    'data/processed/monthly_retention.parquet'
) a

LEFT JOIN read_parquet(
    'data/processed/purchase_retention.parquet'
) p

    ON a.cohort_month = p.cohort_month
    AND a.months_since_first_seen = p.months_since_first_seen

WHERE a.months_since_first_seen = 1

ORDER BY a.cohort_month;
"""

result = con.execute(query).df()

print("\nCOHORT COMPARISON: M1")

print(result.to_string(index=False))


# Save results
con.execute("""
COPY (
    SELECT * FROM read_parquet(
        'data/processed/monthly_retention.parquet'
    )
    WHERE months_since_first_seen = 1
)
TO 'data/processed/m1_active_retention.parquet'
(FORMAT PARQUET, COMPRESSION ZSTD)
""")

con.execute("""
COPY (
    SELECT * FROM read_parquet(
        'data/processed/purchase_retention.parquet'
    )
    WHERE months_since_first_seen = 1
)
TO 'data/processed/m1_purchase_retention.parquet'
(FORMAT PARQUET, COMPRESSION ZSTD)
""")

print("\nSaved M1 retention datasets.")

con.close()
