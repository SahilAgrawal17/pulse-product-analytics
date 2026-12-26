
import duckdb
from pathlib import Path


# =========================================================
# CONFIGURATION
# =========================================================

INPUT_FILE = (
    "data/processed/rfm_segment_next_month_purchase.parquet"
)

MONTHLY_OUTPUT = (
    "data/processed/rfm_segment_monthly_performance.parquet"
)

STABILITY_OUTPUT = (
    "data/processed/rfm_segment_stability_summary.parquet"
)

# April is the last observed month.
# April -> May is not observable and must be excluded.
LAST_OBSERVED_MONTH = "2020-04-01"


# =========================================================
# SETUP
# =========================================================

Path("data/processed").mkdir(
    parents=True,
    exist_ok=True
)

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

print("=" * 70)
print("RFM SEGMENT MONTHLY PERFORMANCE AND STABILITY")
print("=" * 70)


# =========================================================
# 1. LOAD CUSTOMER-LEVEL TRANSITIONS
# =========================================================

print("\nLoading customer-level transition data...")

con.execute(f"""
CREATE OR REPLACE TABLE source_transitions AS

SELECT *

FROM read_parquet('{INPUT_FILE}')
""")

source_count = con.execute("""
SELECT COUNT(*)
FROM source_transitions
""").fetchone()[0]

print(f"Total source records: {source_count:,}")


# =========================================================
# 2. EXCLUDE UNOBSERVABLE TRANSITIONS
# =========================================================

print("\nFiltering observable month transitions...")

con.execute(f"""
CREATE OR REPLACE TABLE valid_transitions AS

SELECT *

FROM source_transitions

WHERE CAST(next_month AS DATE)
      <= DATE '{LAST_OBSERVED_MONTH}'
""")

valid_count = con.execute("""
SELECT COUNT(*)
FROM valid_transitions
""").fetchone()[0]

excluded_count = source_count - valid_count

print(f"Observable customer-month records: {valid_count:,}")
print(f"Excluded future transitions: {excluded_count:,}")


# =========================================================
# 3. MONTHLY PURCHASE PERFORMANCE BY RFM SEGMENT
# =========================================================

print("\nCalculating monthly performance by RFM segment...")

con.execute("""
CREATE OR REPLACE TABLE segment_monthly_performance AS

WITH segment_metrics AS (

    SELECT

        snapshot_month,
        next_month,
        customer_segment,

        COUNT(*) AS eligible_customers,

        COUNT(*) FILTER (
            WHERE purchased_previous_month
        ) AS previous_month_purchasers,

        COUNT(*) FILTER (
            WHERE purchased_next_month
        ) AS next_month_purchasers,

        COUNT(*) FILTER (
            WHERE repeat_purchaser
        ) AS repeat_purchasers,

        COUNT(*) FILTER (
            WHERE reactivated_purchaser
        ) AS reactivated_purchasers,

        COUNT(*) FILTER (
            WHERE NOT purchased_previous_month
        ) AS previous_month_non_purchasers

    FROM valid_transitions

    GROUP BY
        snapshot_month,
        next_month,
        customer_segment

)

SELECT

    snapshot_month,
    next_month,
    customer_segment,

    eligible_customers,
    previous_month_purchasers,
    next_month_purchasers,
    repeat_purchasers,
    reactivated_purchasers,
    previous_month_non_purchasers,

    ROUND(
        100.0 * next_month_purchasers
        / NULLIF(eligible_customers, 0),
        2
    ) AS next_month_purchase_participation_pct,

    ROUND(
        100.0 * repeat_purchasers
        / NULLIF(previous_month_purchasers, 0),
        2
    ) AS repeat_purchase_rate_pct,

    ROUND(
        100.0 * reactivated_purchasers
        / NULLIF(previous_month_non_purchasers, 0),
        2
    ) AS reactivation_rate_pct

FROM segment_metrics
""")


# =========================================================
# 4. RANK SEGMENTS WITHIN EACH MONTH
# =========================================================

print("\nCalculating monthly segment rankings...")

con.execute("""
CREATE OR REPLACE TABLE segment_monthly_rankings AS

SELECT

    *,

    RANK() OVER (
        PARTITION BY snapshot_month
        ORDER BY
            next_month_purchase_participation_pct DESC
    ) AS purchase_participation_rank,

    RANK() OVER (
        PARTITION BY snapshot_month
        ORDER BY
            repeat_purchase_rate_pct DESC NULLS LAST
    ) AS repeat_purchase_rank,

    RANK() OVER (
        PARTITION BY snapshot_month
        ORDER BY
            reactivation_rate_pct DESC NULLS LAST
    ) AS reactivation_rank

FROM segment_monthly_performance
""")


# =========================================================
# 5. DISPLAY MONTHLY PERFORMANCE
# =========================================================

print("\n" + "=" * 70)
print("MONTHLY PURCHASE PERFORMANCE BY RFM SEGMENT")
print("=" * 70)

monthly_result = con.execute("""
SELECT

    snapshot_month,
    next_month,
    customer_segment,

    eligible_customers,
    previous_month_purchasers,
    next_month_purchasers,

    repeat_purchasers,
    reactivated_purchasers,

    next_month_purchase_participation_pct,
    repeat_purchase_rate_pct,
    reactivation_rate_pct,

    purchase_participation_rank

FROM segment_monthly_rankings

ORDER BY

    snapshot_month,
    purchase_participation_rank,
    customer_segment
""").df()

print(monthly_result.to_string(index=False))


# =========================================================
# 6. SEGMENT PERFORMANCE STABILITY SUMMARY
# =========================================================

print("\nCalculating segment performance stability...")

con.execute("""
CREATE OR REPLACE TABLE segment_stability_summary AS

SELECT

    customer_segment,

    COUNT(*) AS months_observed,

    -- Next-month purchase participation

    ROUND(
        AVG(next_month_purchase_participation_pct),
        2
    ) AS avg_purchase_participation_pct,

    ROUND(
        MIN(next_month_purchase_participation_pct),
        2
    ) AS min_purchase_participation_pct,

    ROUND(
        MAX(next_month_purchase_participation_pct),
        2
    ) AS max_purchase_participation_pct,

    ROUND(
        MAX(next_month_purchase_participation_pct)
        - MIN(next_month_purchase_participation_pct),
        2
    ) AS purchase_participation_range_pp,

    ROUND(
        STDDEV_POP(next_month_purchase_participation_pct),
        2
    ) AS purchase_participation_stddev_pp,

    -- Repeat purchase rate

    ROUND(
        AVG(repeat_purchase_rate_pct),
        2
    ) AS avg_repeat_purchase_rate_pct,

    ROUND(
        MIN(repeat_purchase_rate_pct),
        2
    ) AS min_repeat_purchase_rate_pct,

    ROUND(
        MAX(repeat_purchase_rate_pct),
        2
    ) AS max_repeat_purchase_rate_pct,

    ROUND(
        STDDEV_POP(repeat_purchase_rate_pct),
        2
    ) AS repeat_purchase_rate_stddev_pp,

    -- Reactivation rate

    ROUND(
        AVG(reactivation_rate_pct),
        2
    ) AS avg_reactivation_rate_pct,

    ROUND(
        MIN(reactivation_rate_pct),
        2
    ) AS min_reactivation_rate_pct,

    ROUND(
        MAX(reactivation_rate_pct),
        2
    ) AS max_reactivation_rate_pct,

    ROUND(
        STDDEV_POP(reactivation_rate_pct),
        2
    ) AS reactivation_rate_stddev_pp,

    -- Average monthly ranking

    ROUND(
        AVG(purchase_participation_rank),
        2
    ) AS avg_purchase_participation_rank

FROM segment_monthly_rankings

GROUP BY customer_segment
""")


# =========================================================
# 7. DISPLAY STABILITY SUMMARY
# =========================================================

print("\n" + "=" * 70)
print("RFM SEGMENT PERFORMANCE STABILITY")
print("=" * 70)

stability_result = con.execute("""
SELECT *

FROM segment_stability_summary

ORDER BY
    avg_purchase_participation_pct DESC
""").df()

print(stability_result.to_string(index=False))


# =========================================================
# 8. VALIDATION - CUSTOMER-LEVEL TRANSITIONS
# =========================================================

print("\n" + "=" * 70)
print("CUSTOMER-LEVEL VALIDATION")
print("=" * 70)

validation = con.execute("""
WITH checks AS (

    SELECT

        COUNT(*) AS total_customer_months,

        COUNT(
            DISTINCT (user_id, snapshot_month)
        ) AS unique_customer_month_pairs,

        COUNT(*) FILTER (

            WHERE next_month !=
                (snapshot_month + INTERVAL '1 month')::DATE

        ) AS invalid_month_transitions,

        COUNT(*) FILTER (

            WHERE purchased_previous_month IS NULL
               OR purchased_next_month IS NULL
               OR repeat_purchaser IS NULL
               OR reactivated_purchaser IS NULL

        ) AS missing_boolean_flags,

        COUNT(*) FILTER (

            WHERE repeat_purchaser
              AND reactivated_purchaser

        ) AS overlapping_repeat_reactivation,

        COUNT(*) FILTER (

            WHERE purchased_next_month
              AND NOT repeat_purchaser
              AND NOT reactivated_purchaser

        ) AS unclassified_next_month_purchasers,

        COUNT(*) FILTER (

            WHERE repeat_purchaser
              AND (
                  NOT purchased_previous_month
                  OR NOT purchased_next_month
              )

        ) AS invalid_repeat_classification,

        COUNT(*) FILTER (

            WHERE reactivated_purchaser
              AND (
                  purchased_previous_month
                  OR NOT purchased_next_month
              )

        ) AS invalid_reactivation_classification,

        COUNT(*) FILTER (

            WHERE customer_segment IS NULL

        ) AS missing_segments,

        COUNT(*) FILTER (

            WHERE NOT purchased_next_month
              AND (
                  repeat_purchaser
                  OR reactivated_purchaser
              )

        ) AS invalid_non_purchaser_classification

    FROM valid_transitions

)

SELECT

    *,

    total_customer_months
    - unique_customer_month_pairs
        AS duplicate_customer_month_pairs

FROM checks
""").df()

print(validation.to_string(index=False))


# =========================================================
# 9. VALIDATION - MONTHLY AGGREGATIONS
# =========================================================

print("\n" + "=" * 70)
print("MONTHLY AGGREGATION VALIDATION")
print("=" * 70)

aggregation_validation = con.execute("""
SELECT

    COUNT(*) AS segment_month_records,

    COUNT(*) FILTER (

        WHERE next_month_purchasers
              != repeat_purchasers
                 + reactivated_purchasers

    ) AS invalid_purchase_partition,

    COUNT(*) FILTER (

        WHERE previous_month_purchasers
              > eligible_customers

    ) AS invalid_previous_purchaser_counts,

    COUNT(*) FILTER (

        WHERE next_month_purchasers
              > eligible_customers

    ) AS invalid_next_purchaser_counts,

    COUNT(*) FILTER (

        WHERE repeat_purchasers
              > previous_month_purchasers

    ) AS invalid_repeat_counts,

    COUNT(*) FILTER (

        WHERE reactivated_purchasers
              > previous_month_non_purchasers

    ) AS invalid_reactivation_counts,

    COUNT(*) FILTER (

        WHERE next_month_purchase_participation_pct < 0
           OR next_month_purchase_participation_pct > 100

    ) AS invalid_participation_percentages

FROM segment_monthly_performance
""").df()

print(aggregation_validation.to_string(index=False))


# =========================================================
# 10. SAVE MONTHLY PERFORMANCE OUTPUT
# =========================================================

print("\nSaving monthly performance output...")

con.execute(f"""
COPY segment_monthly_rankings

TO '{MONTHLY_OUTPUT}'

(FORMAT PARQUET, COMPRESSION ZSTD)
""")


# =========================================================
# 11. SAVE STABILITY SUMMARY OUTPUT
# =========================================================

print("Saving segment stability summary...")

con.execute(f"""
COPY segment_stability_summary

TO '{STABILITY_OUTPUT}'

(FORMAT PARQUET, COMPRESSION ZSTD)
""")


# =========================================================
# 12. COMPLETION
# =========================================================

print("\n" + "=" * 70)
print("ANALYSIS COMPLETED")
print("=" * 70)

print("\nGenerated files:")

print(f"1. {MONTHLY_OUTPUT}")
print(f"2. {STABILITY_OUTPUT}")

print("\nObservable transitions included:")
print("October 2019 -> November 2019")
print("November 2019 -> December 2019")
print("December 2019 -> January 2020")
print("January 2020 -> February 2020")
print("February 2020 -> March 2020")
print("March 2020 -> April 2020")

print("\nApril 2020 -> May 2020 excluded.")

con.close()
