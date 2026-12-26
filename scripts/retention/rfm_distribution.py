
import duckdb

# --------------------------------------------------
# 1. CONNECT TO DUCKDB
# --------------------------------------------------

con = duckdb.connect()

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")


# --------------------------------------------------
# 2. LOAD CUSTOMER RFM DATA
# --------------------------------------------------

con.execute("""
    CREATE OR REPLACE VIEW customer_rfm AS
    SELECT *
    FROM read_parquet('data/processed/customer_rfm.parquet')
""")


# --------------------------------------------------
# 3. RFM PERCENTILE DISTRIBUTION
# --------------------------------------------------

print("\nRFM PERCENTILE DISTRIBUTION")

percentiles = con.execute("""
    SELECT
        'Recency' AS metric,

        MIN(recency) AS min_value,

        QUANTILE_CONT(recency, 0.25) AS p25,
        QUANTILE_CONT(recency, 0.50) AS p50,
        QUANTILE_CONT(recency, 0.75) AS p75,
        QUANTILE_CONT(recency, 0.90) AS p90,
        QUANTILE_CONT(recency, 0.95) AS p95,
        QUANTILE_CONT(recency, 0.99) AS p99,

        MAX(recency) AS max_value

    FROM customer_rfm

    UNION ALL

    SELECT
        'Frequency',

        MIN(frequency),

        QUANTILE_CONT(frequency, 0.25),
        QUANTILE_CONT(frequency, 0.50),
        QUANTILE_CONT(frequency, 0.75),
        QUANTILE_CONT(frequency, 0.90),
        QUANTILE_CONT(frequency, 0.95),
        QUANTILE_CONT(frequency, 0.99),

        MAX(frequency)

    FROM customer_rfm

    UNION ALL

    SELECT
        'Monetary',

        MIN(monetary),

        QUANTILE_CONT(monetary, 0.25),
        QUANTILE_CONT(monetary, 0.50),
        QUANTILE_CONT(monetary, 0.75),
        QUANTILE_CONT(monetary, 0.90),
        QUANTILE_CONT(monetary, 0.95),
        QUANTILE_CONT(monetary, 0.99),

        MAX(monetary)

    FROM customer_rfm
""").df()

print(percentiles.to_string(index=False))


# --------------------------------------------------
# 4. FREQUENCY DISTRIBUTION
# --------------------------------------------------

print("\nFREQUENCY DISTRIBUTION")

frequency_distribution = con.execute("""
    SELECT
        frequency,

        COUNT(*) AS customers,

        ROUND(
            COUNT(*) * 100.0 /
            SUM(COUNT(*)) OVER (),
            2
        ) AS customer_percentage

    FROM customer_rfm

    GROUP BY frequency

    ORDER BY frequency

    LIMIT 20
""").df()

print(frequency_distribution.to_string(index=False))


# --------------------------------------------------
# 5. CUSTOMER CONCENTRATION BY MONETARY VALUE
# --------------------------------------------------

print("\nMONETARY CUSTOMER CONCENTRATION")

monetary_concentration = con.execute("""
    WITH customer_values AS (

        SELECT
            user_id,
            monetary,

            NTILE(10) OVER (
                ORDER BY monetary DESC
            ) AS value_decile

        FROM customer_rfm

    )

    SELECT
        value_decile,

        COUNT(*) AS customers,

        ROUND(AVG(monetary), 2) AS avg_monetary,

        ROUND(SUM(monetary), 2) AS total_monetary,

        ROUND(
            SUM(monetary) * 100.0 /
            SUM(SUM(monetary)) OVER (),
            2
        ) AS monetary_contribution_pct

    FROM customer_values

    GROUP BY value_decile

    ORDER BY value_decile

""").df()

print(monetary_concentration.to_string(index=False))


# --------------------------------------------------
# 6. CLOSE CONNECTION
# --------------------------------------------------

con.close()
