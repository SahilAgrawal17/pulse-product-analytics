
import duckdb

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

# --------------------------------------------------
# 1. LOAD MONTHLY RFM SNAPSHOTS
# --------------------------------------------------

con.execute("""
    CREATE OR REPLACE TABLE monthly_rfm AS

    SELECT *
    FROM read_parquet(
        'data/processed/rfm_monthly_snapshots.parquet'
    )
""")

# --------------------------------------------------
# 2. IDENTIFY MONTH-TO-MONTH CUSTOMER MOVEMENTS
# --------------------------------------------------

con.execute("""
    CREATE OR REPLACE TABLE customer_movements AS

    WITH ordered_snapshots AS (
        SELECT
            user_id,
            snapshot_month,
            customer_segment,
            monetary,

            LEAD(snapshot_month) OVER (
                PARTITION BY user_id
                ORDER BY snapshot_month
            ) AS next_month,

            LEAD(customer_segment) OVER (
                PARTITION BY user_id
                ORDER BY snapshot_month
            ) AS next_segment,

            LEAD(monetary) OVER (
                PARTITION BY user_id
                ORDER BY snapshot_month
            ) AS next_monetary

        FROM monthly_rfm
    )

    SELECT
        user_id,
        snapshot_month,
        next_month,

        customer_segment AS from_segment,
        next_segment AS to_segment,

        monetary AS from_monetary,
        next_monetary AS to_monetary

    FROM ordered_snapshots

    WHERE next_month IS NOT NULL
      AND DATE_DIFF(
          'month',
          snapshot_month,
          next_month
      ) = 1
""")

# --------------------------------------------------
# 3. CLASSIFY CUSTOMER MOVEMENTS
# --------------------------------------------------

con.execute("""
    CREATE OR REPLACE TABLE classified_movements AS

    WITH segment_groups AS (
        SELECT
            *,

            CASE
                WHEN from_segment IN (
                    'Champions',
                    'Loyal customers',
                    'Potential loyal',
                    'Recent high-value'
                ) THEN 'High engagement'

                WHEN from_segment IN (
                    'Recent one-time / occasional',
                    'Mid-recency occasional'
                ) THEN 'Occasional'

                WHEN from_segment IN (
                    'Cooling off',
                    'At-risk repeat',
                    'At-risk high-value',
                    'Hibernating'
                ) THEN 'At-risk'

                ELSE 'Data review'
            END AS from_group,

            CASE
                WHEN to_segment IN (
                    'Champions',
                    'Loyal customers',
                    'Potential loyal',
                    'Recent high-value'
                ) THEN 'High engagement'

                WHEN to_segment IN (
                    'Recent one-time / occasional',
                    'Mid-recency occasional'
                ) THEN 'Occasional'

                WHEN to_segment IN (
                    'Cooling off',
                    'At-risk repeat',
                    'At-risk high-value',
                    'Hibernating'
                ) THEN 'At-risk'

                ELSE 'Data review'
            END AS to_group

        FROM customer_movements
    )

    SELECT
        *,

        CASE
            WHEN from_segment = to_segment
                THEN 'Unchanged'

            WHEN from_group = 'Data review'
              OR to_group = 'Data review'
                THEN 'Data review'

            WHEN from_group = 'At-risk'
             AND to_group IN (
                 'Occasional',
                 'High engagement'
             )
                THEN 'Positive'

            WHEN from_group = 'Occasional'
             AND to_group = 'High engagement'
                THEN 'Positive'

            WHEN from_group = 'High engagement'
             AND to_group IN (
                 'Occasional',
                 'At-risk'
             )
                THEN 'Negative'

            WHEN from_group = 'Occasional'
             AND to_group = 'At-risk'
                THEN 'Negative'

            ELSE 'Other movement'
        END AS movement_type

    FROM segment_groups
""")

# --------------------------------------------------
# 4. OVERALL MOVEMENT DISTRIBUTION
# --------------------------------------------------

print("\\nOVERALL MOVEMENT DISTRIBUTION")

print(con.execute("""
    SELECT
        movement_type,

        COUNT(*) AS customer_transitions,

        ROUND(
            COUNT(*) * 100.0 /
            SUM(COUNT(*)) OVER (),
            2
        ) AS movement_pct,

        ROUND(
            AVG(from_monetary),
            2
        ) AS avg_previous_monetary,

        ROUND(
            AVG(to_monetary),
            2
        ) AS avg_current_monetary,

        ROUND(
            SUM(from_monetary),
            2
        ) AS previous_total_monetary,

        ROUND(
            SUM(to_monetary),
            2
        ) AS current_total_monetary

    FROM classified_movements

    GROUP BY movement_type

    ORDER BY customer_transitions DESC
""").df().to_string(index=False))

# --------------------------------------------------
# 5. MONTHLY MOVEMENT DISTRIBUTION
# --------------------------------------------------

print("\\nMONTHLY MOVEMENT DISTRIBUTION")

print(con.execute("""
    SELECT
        snapshot_month,
        next_month,
        movement_type,

        COUNT(*) AS customers,

        ROUND(
            COUNT(*) * 100.0 /
            SUM(COUNT(*)) OVER (
                PARTITION BY snapshot_month
            ),
            2
        ) AS movement_pct

    FROM classified_movements

    GROUP BY
        snapshot_month,
        next_month,
        movement_type

    ORDER BY
        snapshot_month,
        movement_type
""").df().to_string(index=False))

# --------------------------------------------------
# 6. SEGMENT-WISE MOVEMENT
# --------------------------------------------------

print("\\nSEGMENT-WISE MOVEMENT")

print(con.execute("""
    SELECT
        snapshot_month,
        next_month,
        from_segment,
        movement_type,

        COUNT(*) AS customers,

        ROUND(
            COUNT(*) * 100.0 /
            SUM(COUNT(*)) OVER (
                PARTITION BY snapshot_month, from_segment
            ),
            2
        ) AS movement_pct,

        ROUND(
            AVG(from_monetary),
            2
        ) AS avg_previous_monetary,

        ROUND(
            AVG(to_monetary),
            2
        ) AS avg_current_monetary

    FROM classified_movements

    GROUP BY
        snapshot_month,
        next_month,
        from_segment,
        movement_type

    ORDER BY
        snapshot_month,
        from_segment,
        customers DESC
""").df().to_string(index=False))

# --------------------------------------------------
# 7. SEGMENT GROUP TRANSITIONS
# --------------------------------------------------

print("\\nSEGMENT GROUP TRANSITIONS")

print(con.execute("""
    SELECT
        from_group,
        to_group,

        COUNT(*) AS customers,

        ROUND(
            COUNT(*) * 100.0 /
            SUM(COUNT(*)) OVER (),
            2
        ) AS transition_pct,

        ROUND(
            AVG(from_monetary),
            2
        ) AS avg_previous_monetary,

        ROUND(
            AVG(to_monetary),
            2
        ) AS avg_current_monetary

    FROM classified_movements

    GROUP BY
        from_group,
        to_group

    ORDER BY customers DESC
""").df().to_string(index=False))

# --------------------------------------------------
# 8. TOP INDIVIDUAL SEGMENT TRANSITIONS
# --------------------------------------------------

print("\\nTOP INDIVIDUAL SEGMENT TRANSITIONS")

print(con.execute("""
    SELECT
        from_segment,
        to_segment,

        movement_type,

        COUNT(*) AS customers,

        ROUND(
            COUNT(*) * 100.0 /
            SUM(COUNT(*)) OVER (),
            2
        ) AS transition_pct,

        ROUND(
            AVG(from_monetary),
            2
        ) AS avg_previous_monetary,

        ROUND(
            AVG(to_monetary),
            2
        ) AS avg_current_monetary

    FROM classified_movements

    GROUP BY
        from_segment,
        to_segment,
        movement_type

    ORDER BY customers DESC

    LIMIT 30
""").df().to_string(index=False))

# --------------------------------------------------
# 9. VALIDATION
# --------------------------------------------------

print("\\nVALIDATION")

print(con.execute("""
    SELECT
        COUNT(*) AS total_transitions,

        COUNT(DISTINCT user_id) AS unique_customers,

        COUNT(*) FILTER (
            WHERE movement_type IS NULL
        ) AS missing_movement_types,

        COUNT(*) FILTER (
            WHERE from_monetary IS NULL
               OR to_monetary IS NULL
        ) AS missing_monetary_values,

        COUNT(*) FILTER (
            WHERE next_month IS NULL
               OR DATE_DIFF(
                    'month',
                    snapshot_month,
                    next_month
               ) != 1
        ) AS invalid_month_transitions,

        COUNT(*) FILTER (
            WHERE movement_type = 'Positive'
              AND from_group = 'High engagement'
        ) AS invalid_positive_classifications,

        COUNT(*) FILTER (
            WHERE movement_type = 'Negative'
              AND from_group = 'At-risk'
        ) AS invalid_negative_classifications

    FROM classified_movements
""").df().to_string(index=False))

# --------------------------------------------------
# 10. SAVE CLASSIFIED MOVEMENTS
# --------------------------------------------------

con.execute("""
    COPY classified_movements
    TO 'data/processed/rfm_classified_movements.parquet'
    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

print(
    "\\nSaved: data/processed/rfm_classified_movements.parquet"
)

con.close()
