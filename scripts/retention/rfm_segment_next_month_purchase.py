
import duckdb
from pathlib import Path

# ============================================================
# CONFIGURATION
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data" / "processed"

SOURCE_PATTERN = str(DATA_DIR / "20*.parquet")

SNAPSHOT_FILE = str(
    DATA_DIR / "rfm_monthly_snapshots.parquet"
)

OUTPUT_FILE = str(
    DATA_DIR / "rfm_segment_next_month_purchase.parquet"
)

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

print("\nBuilding previous-month segment to next-month purchase analysis...")


# ============================================================
# 1. VALIDATE INPUT FILES
# ============================================================

if not list(DATA_DIR.glob("20*.parquet")):
    raise FileNotFoundError(
        f"No monthly source Parquet files found in {DATA_DIR}"
    )

if not Path(SNAPSHOT_FILE).exists():
    raise FileNotFoundError(
        f"RFM snapshot file not found: {SNAPSHOT_FILE}"
    )


# ============================================================
# 2. BUILD MONTHLY PURCHASE ACTIVITY
# ============================================================
#
# Use the same candidate-deduplication logic as the RFM
# monthly snapshot analysis.
#
# Monthly activity is calculated independently of RFM segments.
#
# Frequency = distinct purchase sessions.
# Monetary = sum of observed purchase-event prices.
#
# ============================================================

monthly_activity_query = f"""

CREATE OR REPLACE TABLE monthly_purchase_activity AS

WITH purchase_events AS (

    SELECT DISTINCT
        user_id,
        user_session,
        event_time,
        product_id,
        price,
        category_code,
        brand

    FROM read_parquet('{SOURCE_PATTERN}')

    WHERE event_type = 'purchase'

)

SELECT

    user_id,

    DATE_TRUNC('month', event_time)::DATE
        AS purchase_month,

    COUNT(DISTINCT user_session)
        AS purchase_sessions,

    COUNT(*) AS purchase_events,

    SUM(price) AS purchase_value

FROM purchase_events

GROUP BY
    user_id,
    DATE_TRUNC('month', event_time)::DATE

"""

con.execute(monthly_activity_query)


# ============================================================
# 3. PREPARE PREVIOUS-MONTH CUSTOMER SEGMENTS
# ============================================================
#
# Each customer's segment is taken exclusively from the
# previous month's RFM snapshot.
#
# The next month's snapshot is NOT used.
#
# ============================================================

previous_snapshot_query = f"""

CREATE OR REPLACE TABLE previous_month_segments AS

SELECT

    snapshot_month,

    user_id,

    customer_segment,

    recency,

    frequency,

    monetary,

    CASE

        WHEN customer_segment IN (
            'Champions',
            'Loyal customers',
            'Potential loyal',
            'Recent high-value'
        )
        THEN 'High engagement'

        WHEN customer_segment IN (
            'Recent one-time / occasional',
            'Mid-recency occasional'
        )
        THEN 'Occasional'

        WHEN customer_segment IN (
            'Cooling off',
            'At-risk repeat',
            'At-risk high-value',
            'Hibernating'
        )
        THEN 'At-risk'

        ELSE 'Data review'

    END AS segment_group

FROM read_parquet('{SNAPSHOT_FILE}')

"""

con.execute(previous_snapshot_query)


# ============================================================
# 4. CREATE NEXT-MONTH PURCHASE OUTCOMES
# ============================================================
#
# For each customer in a previous-month segment:
#
# Previous-month purchaser:
# Customer purchased in the snapshot month.
#
# Next-month purchaser:
# Customer purchased in the following month.
#
# Repeat purchaser:
# Purchased in both months.
#
# Reactivated purchaser:
# Did not purchase in the previous month but purchased
# in the next month.
#
# Importantly, no future RFM segment is used here.
#
# ============================================================

outcome_query = """

CREATE OR REPLACE TABLE segment_purchase_outcomes AS

WITH customer_outcomes AS (

    SELECT

        segments.snapshot_month,

        (
            segments.snapshot_month
            + INTERVAL '1 month'
        )::DATE AS next_month,

        segments.user_id,

        segments.customer_segment,

        segments.segment_group,

        segments.recency,

        segments.frequency,

        segments.monetary,

        COALESCE(
            previous_activity.purchase_sessions,
            0
        ) AS previous_month_sessions,

        COALESCE(
            next_activity.purchase_sessions,
            0
        ) AS next_month_sessions,

        COALESCE(
            previous_activity.purchase_events,
            0
        ) AS previous_month_events,

        COALESCE(
            next_activity.purchase_events,
            0
        ) AS next_month_events,

        COALESCE(
            previous_activity.purchase_value,
            0
        ) AS previous_month_value,

        COALESCE(
            next_activity.purchase_value,
            0
        ) AS next_month_value

    FROM previous_month_segments segments

    LEFT JOIN monthly_purchase_activity previous_activity

        ON segments.user_id = previous_activity.user_id

        AND segments.snapshot_month =
            previous_activity.purchase_month

    LEFT JOIN monthly_purchase_activity next_activity

        ON segments.user_id = next_activity.user_id

        AND (
            segments.snapshot_month + INTERVAL '1 month'
        )::DATE = next_activity.purchase_month

)

SELECT

    *,

    CASE
        WHEN previous_month_sessions > 0
        THEN 1
        ELSE 0
    END AS purchased_previous_month,

    CASE
        WHEN next_month_sessions > 0
        THEN 1
        ELSE 0
    END AS purchased_next_month,

    CASE
        WHEN previous_month_sessions > 0
         AND next_month_sessions > 0
        THEN 1
        ELSE 0
    END AS repeat_purchaser,

    CASE
        WHEN previous_month_sessions = 0
         AND next_month_sessions > 0
        THEN 1
        ELSE 0
    END AS reactivated_purchaser

FROM customer_outcomes

"""

con.execute(outcome_query)


# ============================================================
# 5. OVERALL NEXT-MONTH PURCHASE PARTICIPATION
# ============================================================
#
# Shows the overall next-month purchase rate for the
# eligible customer population.
#
# ============================================================

overall_query = """

SELECT

    snapshot_month,
    next_month,

    COUNT(*) AS eligible_customers,

    SUM(purchased_previous_month)
        AS previous_month_purchasers,

    SUM(purchased_next_month)
        AS next_month_purchasers,

    SUM(repeat_purchaser)
        AS repeat_purchasers,

    SUM(reactivated_purchaser)
        AS reactivated_purchasers,

    COUNT(*) - SUM(purchased_previous_month)
        AS previous_month_non_purchasers,

    ROUND(
        100.0 * SUM(purchased_next_month)
        / NULLIF(COUNT(*), 0),
        2
    ) AS next_month_purchase_participation_pct,

    ROUND(
        100.0 * SUM(repeat_purchaser)
        / NULLIF(SUM(purchased_previous_month), 0),
        2
    ) AS repeat_purchase_rate_pct,

    ROUND(
        100.0 * SUM(reactivated_purchaser)
        / NULLIF(
            COUNT(*) - SUM(purchased_previous_month),
            0
        ),
        2
    ) AS reactivation_rate_pct

FROM segment_purchase_outcomes

GROUP BY
    snapshot_month,
    next_month

ORDER BY
    snapshot_month

"""

print("\nOVERALL NEXT-MONTH PURCHASE BEHAVIOUR")

overall_df = con.execute(overall_query).df()

print(overall_df.to_string(index=False))


# ============================================================
# 6. NEXT-MONTH PURCHASE BEHAVIOUR BY RFM SEGMENT
# ============================================================
#
# This is the main analysis.
#
# Segment assignment comes from the previous month.
# Purchase outcome comes from the next month.
#
# ============================================================

segment_query = """

SELECT

    snapshot_month,
    next_month,

    customer_segment,

    COUNT(*) AS eligible_customers,

    SUM(purchased_previous_month)
        AS previous_month_purchasers,

    SUM(purchased_next_month)
        AS next_month_purchasers,

    SUM(repeat_purchaser)
        AS repeat_purchasers,

    SUM(reactivated_purchaser)
        AS reactivated_purchasers,

    COUNT(*) - SUM(purchased_previous_month)
        AS previous_month_non_purchasers,

    ROUND(
        100.0 * SUM(purchased_next_month)
        / NULLIF(COUNT(*), 0),
        2
    ) AS next_month_purchase_participation_pct,

    ROUND(
        100.0 * SUM(repeat_purchaser)
        / NULLIF(SUM(purchased_previous_month), 0),
        2
    ) AS repeat_purchase_rate_pct,

    ROUND(
        100.0 * SUM(reactivated_purchaser)
        / NULLIF(
            COUNT(*) - SUM(purchased_previous_month),
            0
        ),
        2
    ) AS reactivation_rate_pct,

    ROUND(
        SUM(next_month_sessions) * 1.0
        / NULLIF(COUNT(*), 0),
        3
    ) AS next_month_sessions_per_eligible_customer,

    ROUND(
        SUM(next_month_sessions) * 1.0
        / NULLIF(SUM(purchased_next_month), 0),
        3
    ) AS next_month_sessions_per_purchaser,

    ROUND(
        SUM(next_month_value)
        / NULLIF(COUNT(*), 0),
        2
    ) AS next_month_value_per_eligible_customer,

    ROUND(
        SUM(next_month_value)
        / NULLIF(SUM(purchased_next_month), 0),
        2
    ) AS next_month_value_per_purchaser

FROM segment_purchase_outcomes

GROUP BY
    snapshot_month,
    next_month,
    customer_segment

ORDER BY
    snapshot_month,
    next_month_purchase_participation_pct DESC

"""

print("\nNEXT-MONTH PURCHASE BEHAVIOUR BY RFM SEGMENT")

segment_df = con.execute(segment_query).df()

print(segment_df.to_string(index=False))


# ============================================================
# 7. NEXT-MONTH PURCHASE BEHAVIOUR BY SEGMENT GROUP
# ============================================================

segment_group_query = """

SELECT

    snapshot_month,
    next_month,

    segment_group,

    COUNT(*) AS eligible_customers,

    SUM(purchased_previous_month)
        AS previous_month_purchasers,

    SUM(purchased_next_month)
        AS next_month_purchasers,

    SUM(repeat_purchaser)
        AS repeat_purchasers,

    SUM(reactivated_purchaser)
        AS reactivated_purchasers,

    COUNT(*) - SUM(purchased_previous_month)
        AS previous_month_non_purchasers,

    ROUND(
        100.0 * SUM(purchased_next_month)
        / NULLIF(COUNT(*), 0),
        2
    ) AS next_month_purchase_participation_pct,

    ROUND(
        100.0 * SUM(repeat_purchaser)
        / NULLIF(SUM(purchased_previous_month), 0),
        2
    ) AS repeat_purchase_rate_pct,

    ROUND(
        100.0 * SUM(reactivated_purchaser)
        / NULLIF(
            COUNT(*) - SUM(purchased_previous_month),
            0
        ),
        2
    ) AS reactivation_rate_pct,

    ROUND(
        SUM(next_month_sessions) * 1.0
        / NULLIF(COUNT(*), 0),
        3
    ) AS next_month_sessions_per_eligible_customer,

    ROUND(
        SUM(next_month_value)
        / NULLIF(COUNT(*), 0),
        2
    ) AS next_month_value_per_eligible_customer

FROM segment_purchase_outcomes

GROUP BY
    snapshot_month,
    next_month,
    segment_group

ORDER BY
    snapshot_month,
    next_month_purchase_participation_pct DESC

"""

print("\nNEXT-MONTH PURCHASE BEHAVIOUR BY SEGMENT GROUP")

group_df = con.execute(segment_group_query).df()

print(group_df.to_string(index=False))


# ============================================================
# 8. AGGREGATE PERFORMANCE ACROSS OBSERVED MONTHS
# ============================================================
#
# This pools customer-month observations across transitions.
#
# A customer can appear in multiple months.
# Therefore, these are customer-month observations,
# not unique customers across the entire dataset.
#
# ============================================================

aggregate_query = """

SELECT

    customer_segment,

    COUNT(*) AS total_customer_months,

    COUNT(DISTINCT user_id) AS distinct_customers,

    SUM(purchased_next_month)
        AS next_month_purchasers,

    ROUND(
        100.0 * SUM(purchased_next_month)
        / NULLIF(COUNT(*), 0),
        2
    ) AS pooled_next_month_purchase_pct,

    SUM(repeat_purchaser)
        AS repeat_purchasers,

    ROUND(
        100.0 * SUM(repeat_purchaser)
        / NULLIF(SUM(purchased_previous_month), 0),
        2
    ) AS pooled_repeat_purchase_rate_pct,

    SUM(reactivated_purchaser)
        AS reactivated_purchasers,

    ROUND(
        100.0 * SUM(reactivated_purchaser)
        / NULLIF(
            COUNT(*) - SUM(purchased_previous_month),
            0
        ),
        2
    ) AS pooled_reactivation_rate_pct,

    ROUND(
        SUM(next_month_value)
        / NULLIF(COUNT(*), 0),
        2
    ) AS next_month_value_per_customer_month

FROM segment_purchase_outcomes

GROUP BY
    customer_segment

ORDER BY
    pooled_next_month_purchase_pct DESC

"""

print("\nAGGREGATE PERFORMANCE BY PREVIOUS-MONTH SEGMENT")

aggregate_df = con.execute(aggregate_query).df()

print(aggregate_df.to_string(index=False))


# ============================================================
# 9. VALIDATION
# ============================================================

validation_query = """

SELECT

    COUNT(*) AS total_customer_months,

    COUNT(
        DISTINCT (user_id, snapshot_month)
    ) AS unique_customer_month_pairs,

    COUNT(*) -
    COUNT(
        DISTINCT (user_id, snapshot_month)
    ) AS duplicate_customer_month_pairs,

    SUM(
        CASE
            WHEN previous_month_sessions < 0
              OR next_month_sessions < 0
              OR previous_month_value < 0
              OR next_month_value < 0
            THEN 1
            ELSE 0
        END
    ) AS invalid_metrics,

    SUM(
        CASE
            WHEN next_month <>
                (snapshot_month + INTERVAL '1 month')::DATE
            THEN 1
            ELSE 0
        END
    ) AS invalid_month_transitions,

    SUM(
        CASE
            WHEN customer_segment IS NULL
              OR segment_group IS NULL
            THEN 1
            ELSE 0
        END
    ) AS missing_segments,

    SUM(
        CASE
            WHEN repeat_purchaser = 1
             AND (
                purchased_previous_month <> 1
                OR purchased_next_month <> 1
             )
            THEN 1
            ELSE 0
        END
    ) AS invalid_repeat_classification,

    SUM(
        CASE
            WHEN reactivated_purchaser = 1
             AND (
                purchased_previous_month <> 0
                OR purchased_next_month <> 1
             )
            THEN 1
            ELSE 0
        END
    ) AS invalid_reactivation_classification,

    SUM(
        CASE
            WHEN repeat_purchaser = 1
             AND reactivated_purchaser = 1
            THEN 1
            ELSE 0
        END
    ) AS overlapping_repeat_reactivation,

    SUM(
        CASE
            WHEN purchased_next_month = 1
             AND repeat_purchaser + reactivated_purchaser <> 1
            THEN 1
            ELSE 0
        END
    ) AS unclassified_next_month_purchasers

FROM segment_purchase_outcomes

"""

print("\nVALIDATION")

validation_df = con.execute(validation_query).df()

print(validation_df.to_string(index=False))


# ============================================================
# 10. SAVE CUSTOMER-LEVEL OUTPUT
# ============================================================

con.execute(f"""

    COPY segment_purchase_outcomes

    TO '{OUTPUT_FILE}'

    (FORMAT PARQUET, COMPRESSION ZSTD)

""")

print(f"\nSaved: {OUTPUT_FILE}")


# ============================================================
# 11. CLOSE CONNECTION
# ============================================================

con.close()

print("\nPrevious-month segment to next-month purchase analysis completed.")
