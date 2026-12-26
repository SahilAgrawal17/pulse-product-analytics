
import duckdb

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

INPUT_FILE = "data/processed/rfm_monthly_snapshots.parquet"
OUTPUT_FILE = "data/processed/rfm_potential_loyal_progression.parquet"

# --------------------------------------------------
# 1. LOAD MONTHLY RFM SNAPSHOTS
# --------------------------------------------------

con.execute(f"""
    CREATE OR REPLACE TABLE monthly_rfm AS
    SELECT *
    FROM read_parquet('{INPUT_FILE}')
""")

# --------------------------------------------------
# 2. IDENTIFY CONSECUTIVE MONTH TRANSITIONS
# --------------------------------------------------

con.execute("""
    CREATE OR REPLACE TABLE customer_transitions AS

    WITH ordered_snapshots AS (
        SELECT
            user_id,
            snapshot_month,
            customer_segment,

            LEAD(snapshot_month) OVER (
                PARTITION BY user_id
                ORDER BY snapshot_month
            ) AS next_month,

            LEAD(customer_segment) OVER (
                PARTITION BY user_id
                ORDER BY snapshot_month
            ) AS next_segment

        FROM monthly_rfm
    )

    SELECT
        user_id,
        snapshot_month,
        next_month,
        customer_segment AS from_segment,
        next_segment AS to_segment

    FROM ordered_snapshots

    WHERE next_month IS NOT NULL
      AND DATE_DIFF(
          'month',
          snapshot_month,
          next_month
      ) = 1
""")

# --------------------------------------------------
# 3. FILTER POTENTIAL LOYAL CUSTOMERS
# --------------------------------------------------

con.execute("""
    CREATE OR REPLACE TABLE potential_loyal_transitions AS

    SELECT
        *,

        CASE
            WHEN to_segment = 'Champions'
                THEN 'Became Champions'

            WHEN to_segment = 'Potential loyal'
                THEN 'Remained Potential loyal'

            WHEN to_segment IN (
                'Loyal customers',
                'Recent high-value'
            )
                THEN 'Moved to other high engagement'

            WHEN to_segment IN (
                'Recent one-time / occasional',
                'Mid-recency occasional'
            )
                THEN 'Moved to occasional'

            WHEN to_segment IN (
                'Cooling off',
                'At-risk repeat',
                'At-risk high-value',
                'Hibernating'
            )
                THEN 'Moved to at-risk'

            ELSE 'Data review'
        END AS destination_group

    FROM customer_transitions

    WHERE from_segment = 'Potential loyal'
""")

# --------------------------------------------------
# 4. OVERALL DESTINATION SEGMENT DISTRIBUTION
# --------------------------------------------------

print("\\nOVERALL POTENTIAL LOYAL DESTINATIONS")

print(con.execute("""
    SELECT
        to_segment,

        COUNT(*) AS customer_transitions,

        ROUND(
            COUNT(*) * 100.0 /
            SUM(COUNT(*)) OVER (),
            2
        ) AS transition_pct

    FROM potential_loyal_transitions

    GROUP BY to_segment

    ORDER BY customer_transitions DESC
""").df().to_string(index=False))

# --------------------------------------------------
# 5. OVERALL DESTINATION GROUP DISTRIBUTION
# --------------------------------------------------

print("\\nOVERALL POTENTIAL LOYAL PROGRESSION")

print(con.execute("""
    SELECT
        destination_group,

        COUNT(*) AS customer_transitions,

        ROUND(
            COUNT(*) * 100.0 /
            SUM(COUNT(*)) OVER (),
            2
        ) AS transition_pct

    FROM potential_loyal_transitions

    GROUP BY destination_group

    ORDER BY customer_transitions DESC
""").df().to_string(index=False))

# --------------------------------------------------
# 6. MONTHLY DESTINATION DISTRIBUTION
# --------------------------------------------------

print("\\nMONTHLY POTENTIAL LOYAL DESTINATIONS")

print(con.execute("""
    SELECT
        snapshot_month,
        next_month,
        to_segment,

        COUNT(*) AS customers,

        ROUND(
            COUNT(*) * 100.0 /
            SUM(COUNT(*)) OVER (
                PARTITION BY snapshot_month
            ),
            2
        ) AS transition_pct

    FROM potential_loyal_transitions

    GROUP BY
        snapshot_month,
        next_month,
        to_segment

    ORDER BY
        snapshot_month,
        customers DESC
""").df().to_string(index=False))

# --------------------------------------------------
# 7. MONTHLY PROGRESSION SUMMARY
# --------------------------------------------------

print("\\nMONTHLY POTENTIAL LOYAL PROGRESSION SUMMARY")

print(con.execute("""
    SELECT
        snapshot_month,
        next_month,

        COUNT(*) AS starting_customers,

        COUNT(*) FILTER (
            WHERE to_segment = 'Champions'
        ) AS became_champions,

        COUNT(*) FILTER (
            WHERE to_segment = 'Potential loyal'
        ) AS remained_potential_loyal,

        COUNT(*) FILTER (
            WHERE destination_group =
                'Moved to other high engagement'
        ) AS moved_to_other_high_engagement,

        COUNT(*) FILTER (
            WHERE destination_group = 'Moved to occasional'
        ) AS moved_to_occasional,

        COUNT(*) FILTER (
            WHERE destination_group = 'Moved to at-risk'
        ) AS moved_to_at_risk,

        ROUND(
            COUNT(*) FILTER (
                WHERE to_segment = 'Champions'
            ) * 100.0 / COUNT(*),
            2
        ) AS champion_progression_pct,

        ROUND(
            COUNT(*) FILTER (
                WHERE to_segment = 'Potential loyal'
            ) * 100.0 / COUNT(*),
            2
        ) AS remained_potential_loyal_pct,

        ROUND(
            COUNT(*) FILTER (
                WHERE destination_group IN (
                    'Became Champions',
                    'Moved to other high engagement'
                )
            ) * 100.0 / COUNT(*),
            2
        ) AS moved_to_other_high_engagement_pct,

        ROUND(
            COUNT(*) FILTER (
                WHERE destination_group IN (
                    'Moved to occasional',
                    'Moved to at-risk'
                )
            ) * 100.0 / COUNT(*),
            2
        ) AS moved_to_lower_engagement_pct

    FROM potential_loyal_transitions

    GROUP BY
        snapshot_month,
        next_month

    ORDER BY snapshot_month
""").df().to_string(index=False))

# --------------------------------------------------
# 8. VALIDATION
# --------------------------------------------------

print("\\nVALIDATION")

print(con.execute("""
    SELECT
        COUNT(*) AS total_transitions,

        COUNT(DISTINCT user_id) AS unique_customers,

        COUNT(*) FILTER (
            WHERE from_segment != 'Potential loyal'
        ) AS invalid_source_segments,

        COUNT(*) FILTER (
            WHERE to_segment IS NULL
        ) AS missing_destination_segments,

        COUNT(*) FILTER (
            WHERE destination_group IS NULL
        ) AS missing_destination_groups,

        COUNT(*) FILTER (
            WHERE next_month IS NULL
               OR DATE_DIFF(
                    'month',
                    snapshot_month,
                    next_month
               ) != 1
        ) AS invalid_month_transitions,

        COUNT(*) FILTER (
            WHERE destination_group = 'Data review'
        ) AS data_review_records

    FROM potential_loyal_transitions
""").df().to_string(index=False))

# --------------------------------------------------
# 9. SAVE CUSTOMER-LEVEL TRANSITIONS
# --------------------------------------------------

con.execute(f"""
    COPY potential_loyal_transitions
    TO '{OUTPUT_FILE}'
    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

print(f"\\nSaved: {OUTPUT_FILE}")

con.close()
