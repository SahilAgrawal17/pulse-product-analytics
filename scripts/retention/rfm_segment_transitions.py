
import duckdb

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

# --------------------------------------------------
# 1. RECREATE MONTHLY RFM SNAPSHOTS
# --------------------------------------------------

con.execute("""
CREATE OR REPLACE TABLE monthly_rfm AS

WITH purchase_events AS (
    SELECT DISTINCT
        user_id,
        user_session,
        event_time,
        product_id,
        price,
        category_code,
        brand
    FROM read_parquet('data/processed/20*.parquet')
    WHERE event_type = 'purchase'
),

snapshot_months AS (
    SELECT DISTINCT
        DATE_TRUNC('month', event_time)::DATE AS snapshot_month
    FROM purchase_events
),

customer_metrics AS (
    SELECT
        m.snapshot_month,
        p.user_id,

        DATE_DIFF(
            'day',
            MAX(p.event_time)::DATE,
            (m.snapshot_month + INTERVAL '1 month'
                - INTERVAL '1 day')::DATE
        ) AS recency,

        COUNT(DISTINCT p.user_session) AS frequency,
        SUM(p.price) AS monetary

    FROM snapshot_months m

    JOIN purchase_events p
        ON p.event_time <
           m.snapshot_month + INTERVAL '1 month'

    GROUP BY
        m.snapshot_month,
        p.user_id
),

monthly_thresholds AS (
    SELECT
        snapshot_month,

        QUANTILE_CONT(recency, 0.2) AS r20,
        QUANTILE_CONT(recency, 0.4) AS r40,
        QUANTILE_CONT(recency, 0.6) AS r60,
        QUANTILE_CONT(recency, 0.8) AS r80,

        QUANTILE_CONT(monetary, 0.2) AS m20,
        QUANTILE_CONT(monetary, 0.4) AS m40,
        QUANTILE_CONT(monetary, 0.6) AS m60,
        QUANTILE_CONT(monetary, 0.8) AS m80

    FROM customer_metrics
    GROUP BY snapshot_month
),

scored AS (
    SELECT
        c.*,

        CASE
            WHEN c.recency <= t.r20 THEN 5
            WHEN c.recency <= t.r40 THEN 4
            WHEN c.recency <= t.r60 THEN 3
            WHEN c.recency <= t.r80 THEN 2
            ELSE 1
        END AS r_score,

        CASE
            WHEN c.frequency = 1 THEN 1
            WHEN c.frequency = 2 THEN 2
            WHEN c.frequency BETWEEN 3 AND 4 THEN 3
            WHEN c.frequency BETWEEN 5 AND 9 THEN 4
            WHEN c.frequency >= 10 THEN 5
            ELSE NULL
        END AS f_score,

        CASE
            WHEN c.monetary <= t.m20 THEN 1
            WHEN c.monetary <= t.m40 THEN 2
            WHEN c.monetary <= t.m60 THEN 3
            WHEN c.monetary <= t.m80 THEN 4
            ELSE 5
        END AS m_score

    FROM customer_metrics c

    JOIN monthly_thresholds t
        ON c.snapshot_month = t.snapshot_month
),

segmented AS (
    SELECT
        *,

        CASE
            WHEN f_score IS NULL
                THEN 'Data review'

            WHEN r_score >= 4
                AND f_score >= 4
                AND m_score >= 4
                THEN 'Champions'

            WHEN r_score >= 3
                AND f_score >= 4
                THEN 'Loyal customers'

            WHEN r_score >= 4
                AND m_score = 5
                THEN 'Recent high-value'

            WHEN r_score >= 4
                AND f_score = 3
                THEN 'Potential loyal'

            WHEN r_score >= 4
                AND f_score <= 2
                THEN 'Recent one-time / occasional'

            WHEN r_score <= 2
                AND m_score >= 4
                THEN 'At-risk high-value'

            WHEN r_score <= 2
                AND f_score >= 3
                THEN 'At-risk repeat'

            WHEN r_score = 1
                AND f_score <= 2
                THEN 'Hibernating'

            WHEN r_score = 2
                AND f_score <= 2
                THEN 'Cooling off'

            ELSE 'Mid-recency occasional'
        END AS customer_segment

    FROM scored
)

SELECT
    snapshot_month,
    user_id,
    recency,
    frequency,
    monetary,
    r_score,
    f_score,
    m_score,
    customer_segment
FROM segmented;
""")

# --------------------------------------------------
# 2. IDENTIFY CONSECUTIVE MONTH SNAPSHOTS
# --------------------------------------------------

con.execute("""
CREATE OR REPLACE TABLE segment_transitions AS

WITH month_pairs AS (
    SELECT
        snapshot_month AS from_month,
        LEAD(snapshot_month) OVER (
            ORDER BY snapshot_month
        ) AS to_month
    FROM (
        SELECT DISTINCT snapshot_month
        FROM monthly_rfm
    )
),

paired_customers AS (
    SELECT
        p.from_month,
        p.to_month,
        old.user_id,
        old.customer_segment AS from_segment,
        new.customer_segment AS to_segment

    FROM month_pairs p

    JOIN monthly_rfm old
        ON old.snapshot_month = p.from_month

    JOIN monthly_rfm new
        ON new.snapshot_month = p.to_month
        AND new.user_id = old.user_id

    WHERE p.to_month IS NOT NULL
)

SELECT
    from_month,
    to_month,
    from_segment,
    to_segment,
    COUNT(*) AS customers

FROM paired_customers

GROUP BY
    from_month,
    to_month,
    from_segment,
    to_segment;
""")

# --------------------------------------------------
# 3. TRANSITION MATRIX
# --------------------------------------------------

print("\\nMONTH-TO-MONTH SEGMENT TRANSITIONS")

print(
    con.execute("""
        SELECT
            from_month,
            to_month,
            from_segment,
            to_segment,
            customers
        FROM segment_transitions
        ORDER BY
            from_month,
            from_segment,
            customers DESC
    """).df().to_string(index=False)
)

# --------------------------------------------------
# 4. SEGMENT MOVEMENT PERCENTAGES
# --------------------------------------------------

print("\\nSEGMENT TRANSITION PERCENTAGES")

print(
    con.execute("""
        WITH transition_totals AS (
            SELECT
                from_month,
                to_month,
                from_segment,
                SUM(customers) AS starting_customers
            FROM segment_transitions
            GROUP BY
                from_month,
                to_month,
                from_segment
        )

        SELECT
            t.from_month,
            t.to_month,
            t.from_segment,
            t.to_segment,
            t.customers,
            ROUND(
                100.0 * t.customers
                / NULLIF(s.starting_customers, 0),
                2
            ) AS transition_pct

        FROM segment_transitions t

        JOIN transition_totals s
            ON t.from_month = s.from_month
            AND t.to_month = s.to_month
            AND t.from_segment = s.from_segment

        ORDER BY
            t.from_month,
            t.from_segment,
            t.customers DESC
    """).df().to_string(index=False)
)

# --------------------------------------------------
# 5. SAME-SEGMENT RETENTION
# --------------------------------------------------

print("\\nSEGMENT STABILITY")

print(
    con.execute("""
        WITH transition_totals AS (
            SELECT
                from_month,
                to_month,
                from_segment,
                SUM(customers) AS starting_customers
            FROM segment_transitions
            GROUP BY
                from_month,
                to_month,
                from_segment
        ),

        stable_customers AS (
            SELECT
                from_month,
                to_month,
                from_segment,
                SUM(customers) AS unchanged_customers
            FROM segment_transitions
            WHERE from_segment = to_segment
            GROUP BY
                from_month,
                to_month,
                from_segment
        )

        SELECT
            t.from_month,
            t.to_month,
            t.from_segment,
            t.starting_customers,
            COALESCE(s.unchanged_customers, 0)
                AS unchanged_customers,

            ROUND(
                100.0 * COALESCE(s.unchanged_customers, 0)
                / NULLIF(t.starting_customers, 0),
                2
            ) AS unchanged_pct

        FROM transition_totals t

        LEFT JOIN stable_customers s
            ON t.from_month = s.from_month
            AND t.to_month = s.to_month
            AND t.from_segment = s.from_segment

        ORDER BY
            t.from_month,
            t.from_segment
    """).df().to_string(index=False)
)

# --------------------------------------------------
# 6. NEWLY OBSERVED PURCHASING CUSTOMERS
# --------------------------------------------------

print("\\nNEWLY OBSERVED PURCHASING CUSTOMERS")

print(
    con.execute("""
        WITH first_purchase_month AS (
            SELECT
                user_id,
                MIN(snapshot_month) AS first_purchase_month
            FROM monthly_rfm
            GROUP BY user_id
        )

        SELECT
            first_purchase_month,
            COUNT(*) AS newly_observed_purchasers

        FROM first_purchase_month

        GROUP BY first_purchase_month
        ORDER BY first_purchase_month
    """).df().to_string(index=False)
)

# --------------------------------------------------
# 7. VALIDATION
# --------------------------------------------------

print("\\nTRANSITION VALIDATION")

print(
    con.execute("""
        WITH transition_totals AS (
            SELECT
                from_month,
                to_month,
                from_segment,
                SUM(customers) AS transition_customers
            FROM segment_transitions
            GROUP BY
                from_month,
                to_month,
                from_segment
        ),

        snapshot_totals AS (
            SELECT
                snapshot_month,
                customer_segment,
                COUNT(*) AS snapshot_customers
            FROM monthly_rfm
            GROUP BY
                snapshot_month,
                customer_segment
        )

        SELECT
            t.from_month,
            t.to_month,
            t.from_segment,
            t.transition_customers,
            s.snapshot_customers,

            t.transition_customers <= s.snapshot_customers
                AS valid_transition_count

        FROM transition_totals t

        JOIN snapshot_totals s
            ON t.from_month = s.snapshot_month
            AND t.from_segment = s.customer_segment

        ORDER BY
            t.from_month,
            t.from_segment
    """).df().to_string(index=False)
)

print("\\nAnalysis completed successfully.")

con.close()
