
import duckdb

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

SNAPSHOT_FILE = "data/processed/rfm_monthly_snapshots.parquet"

MONTHLY_FILES = [
    "data/processed/2019-10.parquet",
    "data/processed/2019-11.parquet",
    "data/processed/2019-12.parquet",
    "data/processed/2020-01.parquet",
    "data/processed/2020-02.parquet",
    "data/processed/2020-03.parquet",
    "data/processed/2020-04.parquet",
]

OUTPUT_FILE = "data/processed/rfm_potential_loyal_behavior.parquet"

# --------------------------------------------------
# 1. LOAD MONTHLY RFM SNAPSHOTS
# --------------------------------------------------

con.execute(f"""
    CREATE OR REPLACE TABLE monthly_rfm AS
    SELECT *
    FROM read_parquet('{SNAPSHOT_FILE}')
""")

# --------------------------------------------------
# 2. LOAD AND DEDUPLICATE PURCHASE EVENTS
# --------------------------------------------------

con.execute("""
    CREATE OR REPLACE TABLE purchase_events AS

    SELECT DISTINCT
        user_id,
        user_session,
        event_time,
        product_id,
        price,
        category_code,
        brand

    FROM read_parquet(?)

    WHERE event_type = 'purchase'
""", [MONTHLY_FILES])

# --------------------------------------------------
# 3. CALCULATE ACTUAL MONTHLY PURCHASE BEHAVIOUR
# --------------------------------------------------

con.execute("""
    CREATE OR REPLACE TABLE monthly_purchase_behavior AS

    SELECT
        user_id,

        DATE_TRUNC(
            'month',
            event_time
        )::DATE AS purchase_month,

        COUNT(DISTINCT user_session)
            AS monthly_purchase_sessions,

        COUNT(*) AS monthly_purchase_events,

        SUM(price) AS monthly_purchase_value

    FROM purchase_events

    GROUP BY
        user_id,
        DATE_TRUNC('month', event_time)::DATE
""")

# --------------------------------------------------
# 4. CREATE CONSECUTIVE MONTH SNAPSHOT TRANSITIONS
# --------------------------------------------------

con.execute("""
    CREATE OR REPLACE TABLE snapshot_transitions AS

    WITH ordered_snapshots AS (
        SELECT
            user_id,
            snapshot_month,
            customer_segment,

            recency,
            frequency,
            monetary,

            r_score,
            f_score,
            m_score,

            LEAD(snapshot_month) OVER (
                PARTITION BY user_id
                ORDER BY snapshot_month
            ) AS next_month,

            LEAD(customer_segment) OVER (
                PARTITION BY user_id
                ORDER BY snapshot_month
            ) AS next_segment,

            LEAD(recency) OVER (
                PARTITION BY user_id
                ORDER BY snapshot_month
            ) AS next_recency,

            LEAD(frequency) OVER (
                PARTITION BY user_id
                ORDER BY snapshot_month
            ) AS next_frequency,

            LEAD(monetary) OVER (
                PARTITION BY user_id
                ORDER BY snapshot_month
            ) AS next_monetary,

            LEAD(r_score) OVER (
                PARTITION BY user_id
                ORDER BY snapshot_month
            ) AS next_r_score,

            LEAD(f_score) OVER (
                PARTITION BY user_id
                ORDER BY snapshot_month
            ) AS next_f_score,

            LEAD(m_score) OVER (
                PARTITION BY user_id
                ORDER BY snapshot_month
            ) AS next_m_score

        FROM monthly_rfm
    )

    SELECT
        *,

        next_recency - recency
            AS raw_recency_change,

        next_frequency - frequency
            AS frequency_change,

        next_monetary - monetary
            AS monetary_change,

        next_r_score - r_score
            AS r_score_change,

        next_f_score - f_score
            AS f_score_change,

        next_m_score - m_score
            AS m_score_change,

        DATE_DIFF(
            'day',
            LAST_DAY(snapshot_month),
            LAST_DAY(next_month)
        ) AS days_between_month_ends

    FROM ordered_snapshots

    WHERE next_month IS NOT NULL
      AND DATE_DIFF(
          'month',
          snapshot_month,
          next_month
      ) = 1
      AND customer_segment = 'Potential loyal'
""")

# --------------------------------------------------
# 5. JOIN ACTUAL PURCHASE ACTIVITY IN NEXT MONTH
# --------------------------------------------------

con.execute("""
    CREATE OR REPLACE TABLE potential_loyal_behavior AS

    SELECT
        t.*,

        COALESCE(
            p.monthly_purchase_sessions,
            0
        ) AS next_month_purchase_sessions,

        COALESCE(
            p.monthly_purchase_events,
            0
        ) AS next_month_purchase_events,

        COALESCE(
            p.monthly_purchase_value,
            0
        ) AS next_month_purchase_value,

        CASE
            WHEN p.user_id IS NOT NULL THEN 1
            ELSE 0
        END AS purchased_next_month,

        -- Expected recency if no purchase occurred.
        t.recency + t.days_between_month_ends
            AS expected_recency_without_purchase,

        -- Negative means recency improved beyond
        -- the expected passage of time.
        t.next_recency -
        (
            t.recency + t.days_between_month_ends
        ) AS recency_change_vs_no_purchase

    FROM snapshot_transitions t

    LEFT JOIN monthly_purchase_behavior p
        ON t.user_id = p.user_id
       AND t.next_month = p.purchase_month
""")

# --------------------------------------------------
# 6. CLASSIFY ACTUAL BEHAVIOURAL CHANGES
# --------------------------------------------------

con.execute("""
    CREATE OR REPLACE TABLE potential_loyal_behavior AS

    SELECT
        *,

        CASE
            WHEN purchased_next_month = 1
                THEN 'Purchased next month'
            ELSE 'No purchase next month'
        END AS purchase_status,

        CASE
            WHEN frequency_change > 0
                THEN 'Frequency increased'

            WHEN frequency_change = 0
                THEN 'Frequency unchanged'

            ELSE 'Frequency decreased'
        END AS frequency_movement,

        CASE
            WHEN recency_change_vs_no_purchase < 0
                THEN 'Recency improved'

            WHEN recency_change_vs_no_purchase = 0
                THEN 'No new purchase signal'

            ELSE 'Recency worsened'
        END AS recency_movement,

        CASE
            WHEN next_segment = 'Champions'
                THEN 'Became Champions'

            WHEN next_segment = 'Potential loyal'
                THEN 'Remained Potential loyal'

            WHEN next_segment IN (
                'Loyal customers',
                'Recent high-value'
            )
                THEN 'Moved to other high engagement'

            WHEN next_segment IN (
                'Recent one-time / occasional',
                'Mid-recency occasional'
            )
                THEN 'Moved to occasional'

            WHEN next_segment IN (
                'Cooling off',
                'At-risk repeat',
                'At-risk high-value',
                'Hibernating'
            )
                THEN 'Moved to at-risk'

            ELSE 'Data review'
        END AS destination_group

    FROM potential_loyal_behavior
""")

# --------------------------------------------------
# 7. OVERALL ACTUAL PURCHASE BEHAVIOUR
# --------------------------------------------------

print("\\nOVERALL ACTUAL PURCHASE BEHAVIOUR")

print(con.execute("""
    SELECT
        COUNT(*) AS customer_transitions,

        COUNT(*) FILTER (
            WHERE purchased_next_month = 1
        ) AS purchased_next_month,

        ROUND(
            AVG(purchased_next_month) * 100,
            2
        ) AS next_month_purchase_rate_pct,

        ROUND(
            AVG(next_month_purchase_sessions),
            3
        ) AS avg_next_month_purchase_sessions,

        ROUND(
            AVG(next_month_purchase_value),
            2
        ) AS avg_next_month_purchase_value,

        ROUND(
            AVG(frequency_change),
            3
        ) AS avg_frequency_change,

        ROUND(
            AVG(monetary_change),
            2
        ) AS avg_cumulative_monetary_change,

        ROUND(
            AVG(recency_change_vs_no_purchase),
            2
        ) AS avg_recency_change_vs_no_purchase

    FROM potential_loyal_behavior
""").df().to_string(index=False))

# --------------------------------------------------
# 8. BEHAVIOUR BY NEXT-MONTH DESTINATION
# --------------------------------------------------

print("\\nBEHAVIOUR BY DESTINATION GROUP")

print(con.execute("""
    SELECT
        destination_group,

        COUNT(*) AS customer_transitions,

        ROUND(
            COUNT(*) * 100.0 /
            SUM(COUNT(*)) OVER (),
            2
        ) AS transition_pct,

        ROUND(
            AVG(purchased_next_month) * 100,
            2
        ) AS next_month_purchase_rate_pct,

        ROUND(
            AVG(next_month_purchase_sessions),
            3
        ) AS avg_next_month_purchase_sessions,

        ROUND(
            AVG(frequency_change),
            3
        ) AS avg_frequency_change,

        ROUND(
            AVG(monetary_change),
            2
        ) AS avg_cumulative_monetary_change,

        ROUND(
            AVG(recency_change_vs_no_purchase),
            2
        ) AS avg_recency_change_vs_no_purchase,

        ROUND(
            AVG(r_score_change),
            3
        ) AS avg_r_score_change,

        ROUND(
            AVG(f_score_change),
            3
        ) AS avg_f_score_change,

        ROUND(
            AVG(m_score_change),
            3
        ) AS avg_m_score_change

    FROM potential_loyal_behavior

    GROUP BY destination_group

    ORDER BY customer_transitions DESC
""").df().to_string(index=False))

# --------------------------------------------------
# 9. MONTHLY ACTUAL PURCHASE BEHAVIOUR
# --------------------------------------------------

print("\\nMONTHLY ACTUAL PURCHASE BEHAVIOUR")

print(con.execute("""
    SELECT
        snapshot_month,
        next_month,

        COUNT(*) AS starting_customers,

        COUNT(*) FILTER (
            WHERE purchased_next_month = 1
        ) AS actual_next_month_purchasers,

        ROUND(
            AVG(purchased_next_month) * 100,
            2
        ) AS next_month_purchase_rate_pct,

        ROUND(
            AVG(frequency_change),
            3
        ) AS avg_frequency_change,

        ROUND(
            AVG(monetary_change),
            2
        ) AS avg_cumulative_monetary_change,

        ROUND(
            AVG(recency_change_vs_no_purchase),
            2
        ) AS avg_recency_change_vs_no_purchase,

        ROUND(
            AVG(r_score_change),
            3
        ) AS avg_r_score_change,

        ROUND(
            AVG(m_score_change),
            3
        ) AS avg_m_score_change

    FROM potential_loyal_behavior

    GROUP BY
        snapshot_month,
        next_month

    ORDER BY snapshot_month
""").df().to_string(index=False))

# --------------------------------------------------
# 10. SEGMENT CHANGES WITHOUT A NEW PURCHASE
# --------------------------------------------------

print("\\nSEGMENT MOVEMENT WITHOUT A NEXT-MONTH PURCHASE")

print(con.execute("""
    SELECT
        next_segment,

        COUNT(*) AS customer_transitions,

        ROUND(
            COUNT(*) * 100.0 /
            SUM(COUNT(*)) OVER (),
            2
        ) AS transition_pct,

        ROUND(
            AVG(recency_change_vs_no_purchase),
            2
        ) AS avg_recency_change_vs_no_purchase,

        ROUND(
            AVG(r_score_change),
            3
        ) AS avg_r_score_change,

        ROUND(
            AVG(f_score_change),
            3
        ) AS avg_f_score_change,

        ROUND(
            AVG(m_score_change),
            3
        ) AS avg_m_score_change

    FROM potential_loyal_behavior

    WHERE purchased_next_month = 0

    GROUP BY next_segment

    ORDER BY customer_transitions DESC
""").df().to_string(index=False))

# --------------------------------------------------
# 11. MONTHLY RFM SCORING THRESHOLDS
# --------------------------------------------------

print("\\nMONTHLY RECENCY AND MONETARY THRESHOLDS")

print(con.execute("""
    SELECT
        snapshot_month,

        ROUND(
            QUANTILE_CONT(recency, 0.2),
            2
        ) AS recency_q20,

        ROUND(
            QUANTILE_CONT(recency, 0.4),
            2
        ) AS recency_q40,

        ROUND(
            QUANTILE_CONT(recency, 0.6),
            2
        ) AS recency_q60,

        ROUND(
            QUANTILE_CONT(recency, 0.8),
            2
        ) AS recency_q80,

        ROUND(
            QUANTILE_CONT(monetary, 0.2),
            2
        ) AS monetary_q20,

        ROUND(
            QUANTILE_CONT(monetary, 0.4),
            2
        ) AS monetary_q40,

        ROUND(
            QUANTILE_CONT(monetary, 0.6),
            2
        ) AS monetary_q60,

        ROUND(
            QUANTILE_CONT(monetary, 0.8),
            2
        ) AS monetary_q80

    FROM monthly_rfm

    GROUP BY snapshot_month

    ORDER BY snapshot_month
""").df().to_string(index=False))

# --------------------------------------------------
# 12. VALIDATION
# --------------------------------------------------

print("\\nVALIDATION")

print(con.execute("""
    SELECT
        COUNT(*) AS total_transitions,

        COUNT(DISTINCT user_id) AS unique_customers,

        COUNT(*) FILTER (
            WHERE customer_segment != 'Potential loyal'
        ) AS invalid_source_segments,

        COUNT(*) FILTER (
            WHERE next_segment IS NULL
        ) AS missing_destination_segments,

        COUNT(*) FILTER (
            WHERE frequency_change < 0
        ) AS negative_frequency_changes,

        COUNT(*) FILTER (
            WHERE monetary_change < -0.01
        ) AS negative_monetary_changes,

        COUNT(*) FILTER (
            WHERE purchased_next_month = 1
              AND next_month_purchase_sessions = 0
        ) AS purchase_join_mismatches,

        COUNT(*) FILTER (
            WHERE purchased_next_month = 0
              AND next_month_purchase_sessions > 0
        ) AS missing_purchase_matches

    FROM potential_loyal_behavior
""").df().to_string(index=False))

# --------------------------------------------------
# 13. SAVE CUSTOMER-LEVEL RESULTS
# --------------------------------------------------

con.execute(f"""
    COPY potential_loyal_behavior
    TO '{OUTPUT_FILE}'
    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

print(f"\\nSaved: {OUTPUT_FILE}")

con.close()
