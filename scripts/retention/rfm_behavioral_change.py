
import duckdb
from pathlib import Path

# ============================================================
# CONFIGURATION
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data" / "processed"

SOURCE_PATTERN = str(DATA_DIR / "20*.parquet")
SNAPSHOT_FILE = str(DATA_DIR / "rfm_monthly_snapshots.parquet")
OUTPUT_FILE = str(DATA_DIR / "rfm_behavioral_transitions.parquet")

DATA_DIR.mkdir(parents=True, exist_ok=True)

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

print("\nBuilding monthly customer behavioural transitions...")


# ============================================================
# 1. VALIDATE INPUT FILES
# ============================================================

if not list(DATA_DIR.glob("20*.parquet")):
    raise FileNotFoundError(
        f"No monthly source Parquet files found in {DATA_DIR}"
    )

if not Path(SNAPSHOT_FILE).exists():
    raise FileNotFoundError(
        f"Monthly RFM snapshot file not found: {SNAPSHOT_FILE}\n"
        "Run rfm_monthly_snapshots.py first."
    )


# ============================================================
# 2. BUILD MONTHLY PURCHASE ACTIVITY
# ============================================================
#
# We use the same candidate-deduplication logic as the RFM
# analysis. Only exact matches across the selected fields
# are removed.
#
# A purchase session is a proxy for a purchasing occasion.
# It is not a verified order ID.
#
# ============================================================

monthly_purchase_query = f"""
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

),

monthly_activity AS (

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

)

SELECT *
FROM monthly_activity
"""

con.execute(monthly_purchase_query)


# ============================================================
# 3. BUILD MONTHLY CUSTOMER TRANSITIONS
# ============================================================
#
# Each customer is compared between consecutive monthly
# RFM snapshots.
#
# Eligible customers:
# Customers present in the previous month's RFM snapshot.
#
# Repeat purchasers:
# Purchased in both the previous and next month.
#
# Reactivated purchasers:
# Did not purchase in the previous month but purchased
# in the next month.
#
# ============================================================

transition_query = f"""
CREATE OR REPLACE TABLE rfm_behavioral_transitions AS

WITH snapshots AS (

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

),

customer_pairs AS (

    SELECT

        previous.snapshot_month,
        next.snapshot_month AS next_month,

        previous.user_id,

        previous.customer_segment AS from_segment,
        next.customer_segment AS to_segment,

        previous.segment_group AS from_group,
        next.segment_group AS to_group,

        previous.recency AS previous_recency,
        next.recency AS next_recency,

        previous.frequency AS previous_frequency,
        next.frequency AS next_frequency,

        previous.monetary AS previous_monetary,
        next.monetary AS next_monetary

    FROM snapshots previous

    INNER JOIN snapshots next

        ON previous.user_id = next.user_id

        AND next.snapshot_month =
            previous.snapshot_month + INTERVAL '1 month'

),

monthly_behaviour AS (

    SELECT

        pairs.*,

        COALESCE(
            previous_activity.purchase_sessions, 0
        ) AS previous_sessions,

        COALESCE(
            next_activity.purchase_sessions, 0
        ) AS next_sessions,

        COALESCE(
            previous_activity.purchase_value, 0
        ) AS previous_value,

        COALESCE(
            next_activity.purchase_value, 0
        ) AS next_value,

        COALESCE(
            previous_activity.purchase_events, 0
        ) AS previous_events,

        COALESCE(
            next_activity.purchase_events, 0
        ) AS next_events

    FROM customer_pairs pairs

    LEFT JOIN monthly_purchase_activity previous_activity

        ON pairs.user_id = previous_activity.user_id

        AND pairs.snapshot_month =
            previous_activity.purchase_month

    LEFT JOIN monthly_purchase_activity next_activity

        ON pairs.user_id = next_activity.user_id

        AND pairs.next_month =
            next_activity.purchase_month

)

SELECT

    *,

    CASE
        WHEN previous_sessions > 0 THEN 1
        ELSE 0
    END AS purchased_previous_month,

    CASE
        WHEN next_sessions > 0 THEN 1
        ELSE 0
    END AS purchased_next_month,

    CASE
        WHEN previous_sessions > 0
         AND next_sessions > 0
        THEN 1
        ELSE 0
    END AS repeat_purchaser,

    CASE
        WHEN previous_sessions = 0
         AND next_sessions > 0
        THEN 1
        ELSE 0
    END AS reactivated_purchaser

FROM monthly_behaviour
"""

con.execute(transition_query)


# ============================================================
# 4. OVERALL MONTHLY CUSTOMER BEHAVIOUR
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
    ) AS reactivation_rate_pct,

    ROUND(
        SUM(previous_sessions) * 1.0
        / NULLIF(COUNT(*), 0),
        3
    ) AS previous_avg_sessions_per_customer,

    ROUND(
        SUM(next_sessions) * 1.0
        / NULLIF(COUNT(*), 0),
        3
    ) AS next_avg_sessions_per_customer,

    ROUND(
        SUM(previous_sessions) * 1.0
        / NULLIF(SUM(purchased_previous_month), 0),
        3
    ) AS previous_avg_sessions_among_purchasers,

    ROUND(
        SUM(next_sessions) * 1.0
        / NULLIF(SUM(purchased_next_month), 0),
        3
    ) AS next_avg_sessions_among_purchasers,

    ROUND(
        SUM(previous_value)
        / NULLIF(COUNT(*), 0),
        2
    ) AS previous_avg_value_per_customer,

    ROUND(
        SUM(next_value)
        / NULLIF(COUNT(*), 0),
        2
    ) AS next_avg_value_per_customer,

    ROUND(
        SUM(previous_value)
        / NULLIF(SUM(purchased_previous_month), 0),
        2
    ) AS previous_avg_value_among_purchasers,

    ROUND(
        SUM(next_value)
        / NULLIF(SUM(purchased_next_month), 0),
        2
    ) AS next_avg_value_among_purchasers,

    ROUND(
        100.0 * (
            SUM(next_sessions) - SUM(previous_sessions)
        )
        / NULLIF(SUM(previous_sessions), 0),
        2
    ) AS avg_sessions_change_pct,

    ROUND(
        100.0 * (
            SUM(next_value) - SUM(previous_value)
        )
        / NULLIF(SUM(previous_value), 0),
        2
    ) AS avg_value_change_pct

FROM rfm_behavioral_transitions

GROUP BY
    snapshot_month,
    next_month

ORDER BY
    snapshot_month

"""

print("\nOVERALL MONTHLY CUSTOMER BEHAVIOUR")

overall_df = con.execute(overall_query).df()
print(overall_df.to_string(index=False))


# ============================================================
# 5. BEHAVIOUR BY SEGMENT GROUP TRANSITION
# ============================================================

segment_transition_query = """

SELECT

    snapshot_month,
    next_month,

    from_group,
    to_group,

    COUNT(*) AS customers,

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
    ) AS next_month_purchase_pct,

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
        SUM(previous_sessions) * 1.0
        / NULLIF(COUNT(*), 0),
        3
    ) AS previous_avg_sessions,

    ROUND(
        SUM(next_sessions) * 1.0
        / NULLIF(COUNT(*), 0),
        3
    ) AS next_avg_sessions,

    ROUND(
        SUM(previous_value)
        / NULLIF(COUNT(*), 0),
        2
    ) AS previous_avg_value,

    ROUND(
        SUM(next_value)
        / NULLIF(COUNT(*), 0),
        2
    ) AS next_avg_value

FROM rfm_behavioral_transitions

GROUP BY
    snapshot_month,
    next_month,
    from_group,
    to_group

ORDER BY
    snapshot_month,
    from_group,
    to_group

"""

print("\nBEHAVIOUR BY SEGMENT GROUP TRANSITION")

segment_df = con.execute(segment_transition_query).df()
print(segment_df.to_string(index=False))


# ============================================================
# 6. HIGH ENGAGEMENT MOVEMENT:
#    AT-RISK VS STAYED HIGH ENGAGEMENT
# ============================================================

high_engagement_query = """

SELECT

    snapshot_month,
    next_month,

    CASE

        WHEN to_group = 'At-risk'
            THEN 'Moved to at-risk'

        WHEN to_group = 'High engagement'
            THEN 'Stayed high engagement'

    END AS customer_outcome,

    COUNT(*) AS customers,

    SUM(purchased_next_month)
        AS next_month_purchasers,

    SUM(purchased_previous_month)
        AS previous_month_purchasers,

    SUM(repeat_purchaser)
        AS repeat_purchasers,

    SUM(reactivated_purchaser)
        AS reactivated_purchasers,

    ROUND(
        100.0 * SUM(purchased_next_month)
        / NULLIF(COUNT(*), 0),
        2
    ) AS next_month_purchase_pct,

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
        SUM(previous_sessions) * 1.0
        / NULLIF(COUNT(*), 0),
        3
    ) AS previous_avg_sessions,

    ROUND(
        SUM(next_sessions) * 1.0
        / NULLIF(COUNT(*), 0),
        3
    ) AS next_avg_sessions,

    ROUND(
        SUM(previous_value)
        / NULLIF(COUNT(*), 0),
        2
    ) AS previous_avg_value,

    ROUND(
        SUM(next_value)
        / NULLIF(COUNT(*), 0),
        2
    ) AS next_avg_value,

    ROUND(
        100.0 * (
            SUM(next_sessions) - SUM(previous_sessions)
        )
        / NULLIF(SUM(previous_sessions), 0),
        2
    ) AS avg_sessions_change_pct,

    ROUND(
        100.0 * (
            SUM(next_value) - SUM(previous_value)
        )
        / NULLIF(SUM(previous_value), 0),
        2
    ) AS avg_value_change_pct

FROM rfm_behavioral_transitions

WHERE
    from_group = 'High engagement'

    AND to_group IN (
        'At-risk',
        'High engagement'
    )

GROUP BY
    snapshot_month,
    next_month,
    customer_outcome

ORDER BY
    snapshot_month,
    customer_outcome

"""

print("\nHIGH ENGAGEMENT MOVEMENT: AT-RISK VS STAYED HIGH")

high_engagement_df = con.execute(
    high_engagement_query
).df()

print(high_engagement_df.to_string(index=False))


# ============================================================
# 7. DETAILED HIGH ENGAGEMENT TO AT-RISK TRANSITIONS
# ============================================================

detailed_transition_query = """

SELECT

    snapshot_month,
    next_month,

    from_segment,
    to_segment,

    COUNT(*) AS customers,

    SUM(purchased_next_month)
        AS next_month_purchasers,

    SUM(purchased_previous_month)
        AS previous_month_purchasers,

    SUM(repeat_purchaser)
        AS repeat_purchasers,

    SUM(reactivated_purchaser)
        AS reactivated_purchasers,

    ROUND(
        100.0 * SUM(purchased_next_month)
        / NULLIF(COUNT(*), 0),
        2
    ) AS next_month_purchase_pct,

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
        SUM(previous_sessions) * 1.0
        / NULLIF(COUNT(*), 0),
        3
    ) AS previous_avg_sessions,

    ROUND(
        SUM(next_sessions) * 1.0
        / NULLIF(COUNT(*), 0),
        3
    ) AS next_avg_sessions,

    ROUND(
        SUM(previous_value)
        / NULLIF(COUNT(*), 0),
        2
    ) AS previous_avg_value,

    ROUND(
        SUM(next_value)
        / NULLIF(COUNT(*), 0),
        2
    ) AS next_avg_value

FROM rfm_behavioral_transitions

WHERE
    from_group = 'High engagement'
    AND to_group = 'At-risk'

GROUP BY
    snapshot_month,
    next_month,
    from_segment,
    to_segment

ORDER BY
    snapshot_month,
    customers DESC

"""

print("\nDETAILED HIGH ENGAGEMENT TO AT-RISK TRANSITIONS")

detailed_df = con.execute(
    detailed_transition_query
).df()

print(detailed_df.to_string(index=False))


# ============================================================
# 8. VALIDATION
# ============================================================
#
# Important:
# DuckDB does not support adding BOOLEAN expressions.
# Use CASE WHEN ... THEN 1 ELSE 0 END for validation counts.
#
# ============================================================

validation_query = """

WITH validation AS (

    SELECT

        COUNT(*) AS total_transitions,

        COUNT(
            DISTINCT (user_id, snapshot_month)
        ) AS unique_customer_month_pairs,

        COUNT(*) -
        COUNT(
            DISTINCT (user_id, snapshot_month)
        ) AS duplicate_customer_month_pairs,

        SUM(
            CASE
                WHEN previous_sessions < 0
                  OR next_sessions < 0
                  OR previous_value < 0
                  OR next_value < 0
                THEN 1
                ELSE 0
            END
        ) AS invalid_metrics,

        SUM(
            CASE
                WHEN DATE_DIFF(
                    'month',
                    snapshot_month,
                    next_month
                ) <> 1
                THEN 1
                ELSE 0
            END
        ) AS invalid_month_transitions,

        SUM(
            CASE
                WHEN from_group IS NULL
                  OR to_group IS NULL
                THEN 1
                ELSE 0
            END
        ) AS missing_segment_groups,

        SUM(
            CASE
                WHEN previous_sessions IS NULL
                  OR previous_value IS NULL
                THEN 1
                ELSE 0
            END
        ) AS invalid_previous_values,

        SUM(
            CASE
                WHEN next_sessions IS NULL
                  OR next_value IS NULL
                THEN 1
                ELSE 0
            END
        ) AS invalid_next_values,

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

    FROM rfm_behavioral_transitions

)

SELECT *
FROM validation

"""

print("\nVALIDATION")

validation_df = con.execute(validation_query).df()
print(validation_df.to_string(index=False))


# ============================================================
# 9. SAVE OUTPUT
# ============================================================

con.execute(f"""
    COPY rfm_behavioral_transitions

    TO '{OUTPUT_FILE}'

    (FORMAT PARQUET, COMPRESSION ZSTD)
""")

print(f"\nSaved: {OUTPUT_FILE}")


# ============================================================
# 10. CLOSE CONNECTION
# ============================================================

con.close()

print("\nMonthly customer behavioural transition analysis completed.")
