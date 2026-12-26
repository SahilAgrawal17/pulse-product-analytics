
import duckdb

# Connect to DuckDB
con = duckdb.connect()

# Configure DuckDB
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")


# Build monthly purchase retention data
query = """
CREATE OR REPLACE TABLE purchase_retention AS

WITH monthly_purchasers AS (
    SELECT DISTINCT
        user_id,
        DATE_TRUNC('month', event_time)::DATE AS purchase_month

    FROM read_parquet('data/processed/20*.parquet')

    WHERE event_type = 'purchase'
),

cohort_sizes AS (
    SELECT
        cohort_month,
        COUNT(*) AS cohort_users

    FROM read_parquet('data/processed/user_cohorts.parquet')

    GROUP BY cohort_month
),

cohort_purchases AS (
    SELECT
        c.cohort_month,
        p.purchase_month,

        DATE_DIFF(
            'month',
            c.cohort_month,
            p.purchase_month
        ) AS months_since_first_seen,

        p.user_id

    FROM read_parquet('data/processed/user_cohorts.parquet') c

    INNER JOIN monthly_purchasers p
        ON c.user_id = p.user_id

    WHERE p.purchase_month >= c.cohort_month
)

SELECT
    cp.cohort_month,
    cp.months_since_first_seen,

    MAX(cs.cohort_users) AS cohort_users,

    COUNT(DISTINCT cp.user_id) AS purchasing_users,

    ROUND(
        100.0 * COUNT(DISTINCT cp.user_id)
        / MAX(cs.cohort_users),
        2
    ) AS purchase_retention_pct

FROM cohort_purchases cp

JOIN cohort_sizes cs
    ON cp.cohort_month = cs.cohort_month

GROUP BY
    cp.cohort_month,
    cp.months_since_first_seen;
"""

con.execute(query)


# 1. Display detailed purchase retention
print("\nPURCHASE RETENTION DETAILS")

details = con.execute("""
    SELECT *
    FROM purchase_retention
    ORDER BY cohort_month, months_since_first_seen
""").df()

print(details.to_string(index=False))


# 2. Display purchase retention matrix
print("\nPURCHASE RETENTION MATRIX (%)")

matrix = con.execute("""
    SELECT
        cohort_month,

        MAX(cohort_users) AS cohort_users,

        MAX(purchase_retention_pct) FILTER (
            WHERE months_since_first_seen = 0
        ) AS M0,

        MAX(purchase_retention_pct) FILTER (
            WHERE months_since_first_seen = 1
        ) AS M1,

        MAX(purchase_retention_pct) FILTER (
            WHERE months_since_first_seen = 2
        ) AS M2,

        MAX(purchase_retention_pct) FILTER (
            WHERE months_since_first_seen = 3
        ) AS M3,

        MAX(purchase_retention_pct) FILTER (
            WHERE months_since_first_seen = 4
        ) AS M4,

        MAX(purchase_retention_pct) FILTER (
            WHERE months_since_first_seen = 5
        ) AS M5,

        MAX(purchase_retention_pct) FILTER (
            WHERE months_since_first_seen = 6
        ) AS M6

    FROM purchase_retention

    GROUP BY cohort_month

    ORDER BY cohort_month
""").df()

print(matrix.to_string(index=False))


# 3. Validate purchase retention
print("\nPURCHASE RETENTION VALIDATION")

validation = con.execute("""
    SELECT
        COUNT(*) AS cohort_period_records,

        COUNT(*) FILTER (
            WHERE purchasing_users > cohort_users
        ) AS invalid_purchase_counts,

        COUNT(*) FILTER (
            WHERE purchase_retention_pct < 0
               OR purchase_retention_pct > 100
        ) AS invalid_retention_percentages,

        COUNT(*) FILTER (
            WHERE months_since_first_seen = 0
              AND purchase_retention_pct = 100
        ) AS suspicious_m0_records

    FROM purchase_retention
""").df()

print(validation.to_string(index=False))


# 4. Save purchase retention results
con.execute("""
    COPY purchase_retention
    TO 'data/processed/purchase_retention.parquet'
    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

print("\nSaved: data/processed/purchase_retention.parquet")

con.close()
