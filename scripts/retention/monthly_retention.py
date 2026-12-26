
import duckdb

# Connect to DuckDB
con = duckdb.connect()

# Configure DuckDB
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")


# Build monthly retention data
query = """
CREATE OR REPLACE TABLE monthly_retention AS

WITH monthly_activity AS (
    SELECT DISTINCT
        user_id,
        DATE_TRUNC('month', event_time)::DATE AS activity_month

    FROM read_parquet('data/processed/20*.parquet')
),

cohort_sizes AS (
    SELECT
        cohort_month,
        COUNT(*) AS cohort_users

    FROM read_parquet('data/processed/user_cohorts.parquet')

    GROUP BY cohort_month
),

cohort_activity AS (
    SELECT
        c.cohort_month,
        a.activity_month,

        DATE_DIFF(
            'month',
            c.cohort_month,
            a.activity_month
        ) AS months_since_first_seen,

        a.user_id

    FROM read_parquet('data/processed/user_cohorts.parquet') c

    INNER JOIN monthly_activity a
        ON c.user_id = a.user_id

    WHERE a.activity_month >= c.cohort_month
)

SELECT
    ca.cohort_month,
    ca.months_since_first_seen,

    MAX(cs.cohort_users) AS cohort_users,

    COUNT(DISTINCT ca.user_id) AS retained_users,

    ROUND(
        100.0 * COUNT(DISTINCT ca.user_id)
        / MAX(cs.cohort_users),
        2
    ) AS retention_pct

FROM cohort_activity ca

JOIN cohort_sizes cs
    ON ca.cohort_month = cs.cohort_month

GROUP BY
    ca.cohort_month,
    ca.months_since_first_seen;
"""

con.execute(query)


# 1. Display detailed retention results
print("\nMONTHLY RETENTION DETAILS")

details = con.execute("""
    SELECT *
    FROM monthly_retention
    ORDER BY cohort_month, months_since_first_seen
""").df()

print(details.to_string(index=False))


# 2. Display cohort retention matrix
print("\nCOHORT RETENTION MATRIX (%)")

matrix = con.execute("""
    SELECT
        cohort_month,

        MAX(cohort_users) AS cohort_users,

        MAX(retention_pct) FILTER (
            WHERE months_since_first_seen = 0
        ) AS M0,

        MAX(retention_pct) FILTER (
            WHERE months_since_first_seen = 1
        ) AS M1,

        MAX(retention_pct) FILTER (
            WHERE months_since_first_seen = 2
        ) AS M2,

        MAX(retention_pct) FILTER (
            WHERE months_since_first_seen = 3
        ) AS M3,

        MAX(retention_pct) FILTER (
            WHERE months_since_first_seen = 4
        ) AS M4,

        MAX(retention_pct) FILTER (
            WHERE months_since_first_seen = 5
        ) AS M5,

        MAX(retention_pct) FILTER (
            WHERE months_since_first_seen = 6
        ) AS M6

    FROM monthly_retention

    GROUP BY cohort_month

    ORDER BY cohort_month
""").df()

print(matrix.to_string(index=False))


# 3. Validate retention results
print("\nRETENTION VALIDATION")

validation = con.execute("""
    SELECT
        COUNT(*) AS cohort_period_records,

        COUNT(*) FILTER (
            WHERE retained_users > cohort_users
        ) AS invalid_retention_counts,

        COUNT(*) FILTER (
            WHERE months_since_first_seen = 0
              AND retention_pct <> 100
        ) AS invalid_m0_records

    FROM monthly_retention
""").df()

print(validation.to_string(index=False))


# 4. Save detailed retention results
con.execute("""
    COPY monthly_retention
    TO 'data/processed/monthly_retention.parquet'
    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

print("\nSaved: data/processed/monthly_retention.parquet")

con.close()
