
import duckdb

# Connect to DuckDB
con = duckdb.connect()

# Configure DuckDB
con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

# Find each user's first observed activity
query = """
CREATE OR REPLACE TABLE user_cohorts AS

SELECT
    user_id,

    MIN(event_time) AS first_seen,

    DATE_TRUNC(
        'month',
        MIN(event_time)
    )::DATE AS cohort_month

FROM read_parquet('data/processed/*.parquet')

GROUP BY user_id;
"""

con.execute(query)

# 1. Display cohort sizes
cohort_query = """
SELECT
    cohort_month,
    COUNT(*) AS cohort_users

FROM user_cohorts

GROUP BY cohort_month

ORDER BY cohort_month;
"""

cohort_result = con.execute(cohort_query).df()

print("\nMONTHLY COHORT SIZES")
print(cohort_result.to_string(index=False))

# 2. Overall user statistics
summary_query = """
SELECT
    COUNT(*) AS total_users,

    COUNT(DISTINCT user_id) AS distinct_users,

    COUNT(DISTINCT cohort_month) AS number_of_cohorts,

    MIN(first_seen) AS earliest_activity,

    MAX(first_seen) AS latest_first_activity

FROM user_cohorts;
"""

summary_result = con.execute(summary_query).df()

print("\nCOHORT SUMMARY")
print(summary_result.to_string(index=False))

# 3. Validate cohort assignment
validation_query = """
SELECT
    COUNT(*) AS total_records,

    COUNT(DISTINCT user_id) AS unique_users,

    COUNT(*) - COUNT(DISTINCT user_id)
        AS duplicate_user_records,

    COUNT(*) FILTER (
        WHERE cohort_month IS NULL
    ) AS missing_cohort_months

FROM user_cohorts;
"""

validation_result = con.execute(validation_query).df()

print("\nVALIDATION")
print(validation_result.to_string(index=False))

# 4. Save user-level cohort mapping
con.execute("""
COPY user_cohorts
TO 'data/processed/user_cohorts.parquet'
(FORMAT PARQUET, COMPRESSION ZSTD);
""")

print("\nSaved: data/processed/user_cohorts.parquet")

con.close()
