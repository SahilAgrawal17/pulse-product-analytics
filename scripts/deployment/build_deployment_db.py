
from pathlib import Path
import duckdb

# --------------------------------------------------
# PATHS
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_DIR = PROJECT_ROOT / "data" / "deployment"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_PATH = OUTPUT_DIR / "pulse-deployment.duckdb"

MONTHLY_FILES = [
    "2019-10.parquet",
    "2019-11.parquet",
    "2019-12.parquet",
    "2020-01.parquet",
    "2020-02.parquet",
    "2020-03.parquet",
    "2020-04.parquet",
]

EVENT_FILES = [
    str(DATA_DIR / filename) for filename in MONTHLY_FILES
]

MONTHLY_RETENTION = DATA_DIR / "monthly_retention.parquet"
PURCHASE_RETENTION = DATA_DIR / "purchase_retention.parquet"


def sql_path(path):
    return "'" + str(path).replace("'", "''") + "'"


# --------------------------------------------------
# VALIDATE INPUT FILES
# --------------------------------------------------

required_files = [
    *[Path(file) for file in EVENT_FILES],
    MONTHLY_RETENTION,
    PURCHASE_RETENTION,
]

for file in required_files:
    if not file.exists():
        raise FileNotFoundError(f"Required file not found: {file}")

print("All required Parquet files found.")

# --------------------------------------------------
# CONNECT TO DUCKDB
# --------------------------------------------------

if DATABASE_PATH.exists():
    DATABASE_PATH.unlink()

con = duckdb.connect(str(DATABASE_PATH))

con.execute("SET memory_limit = '6GB'")
con.execute("SET threads = 4")

parquet_files_sql = ", ".join(
    sql_path(file) for file in EVENT_FILES
)

parquet_source = f"read_parquet([{parquet_files_sql}])"

print(f"\nCreating deployment database: {DATABASE_PATH}")

try:
    # --------------------------------------------------
    # 1. OVERVIEW METRICS
    # --------------------------------------------------

    print("\n[1/4] Building overview_metrics...")

    con.execute(f"""
        CREATE TABLE overview_metrics AS

        SELECT
            CAST(COUNT(*) AS DOUBLE) AS total_events,

            CAST(COUNT(DISTINCT user_id) AS DOUBLE)
                AS observed_users,

            CAST(COUNT(*) FILTER (
                WHERE event_type = 'purchase'
            ) AS DOUBLE) AS purchase_events,

            CAST(COUNT(*) FILTER (
                WHERE event_type = 'view'
            ) AS DOUBLE) AS view_events,

            CAST(COUNT(*) FILTER (
                WHERE event_type = 'cart'
            ) AS DOUBLE) AS cart_events

        FROM {parquet_source}
    """)

    print("overview_metrics created.")

    # --------------------------------------------------
    # 2. RETENTION METRICS
    # --------------------------------------------------

    print("\n[2/4] Building retention_metrics...")

    con.execute(f"""
        CREATE TABLE retention_metrics AS

        SELECT
            cohort_month,
            months_since_first_seen,
            cohort_users,
            retained_users AS returning_users,
            retention_pct,
            'active' AS retention_type

        FROM read_parquet({sql_path(MONTHLY_RETENTION)})

        UNION ALL

        SELECT
            cohort_month,
            months_since_first_seen,
            cohort_users,
            purchasing_users AS returning_users,
            purchase_retention_pct AS retention_pct,
            'purchase' AS retention_type

        FROM read_parquet({sql_path(PURCHASE_RETENTION)})
    """)

    print("retention_metrics created.")

    # --------------------------------------------------
    # 3. OVERALL FUNNEL
    # --------------------------------------------------

    print("\n[3/4] Building funnel_metrics...")

    con.execute(f"""
        CREATE TABLE funnel_metrics AS

        WITH session_events AS (
            SELECT
                user_id,
                user_session,

                MIN(event_time) FILTER (
                    WHERE event_type = 'view'
                ) AS first_view,

                MIN(event_time) FILTER (
                    WHERE event_type = 'cart'
                ) AS first_cart,

                MIN(event_time) FILTER (
                    WHERE event_type = 'purchase'
                ) AS first_purchase

            FROM {parquet_source}

            GROUP BY
                user_id,
                user_session
        ),

        funnel AS (
            SELECT
                first_view IS NOT NULL AS viewed,

                first_view IS NOT NULL
                AND first_cart >= first_view AS added_to_cart,

                first_view IS NOT NULL
                AND first_cart >= first_view
                AND first_purchase >= first_cart AS purchased

            FROM session_events
        )

        SELECT
            COUNT(*) FILTER (
                WHERE viewed
            ) AS view_sessions,

            COUNT(*) FILTER (
                WHERE added_to_cart
            ) AS cart_sessions,

            COUNT(*) FILTER (
                WHERE purchased
            ) AS purchase_sessions

        FROM funnel
    """)

    print("funnel_metrics created.")

    # --------------------------------------------------
    # 4. MONTHLY FUNNEL
    # --------------------------------------------------

    print("\n[4/4] Building monthly_funnel_metrics...")

    con.execute(f"""
        CREATE TABLE monthly_funnel_metrics AS

        WITH session_events AS (
            SELECT
                source_month,
                user_id,
                user_session,

                MIN(event_time) FILTER (
                    WHERE event_type = 'view'
                ) AS first_view,

                MIN(event_time) FILTER (
                    WHERE event_type = 'cart'
                ) AS first_cart,

                MIN(event_time) FILTER (
                    WHERE event_type = 'purchase'
                ) AS first_purchase

            FROM {parquet_source}

            GROUP BY
                source_month,
                user_id,
                user_session
        ),

        funnel AS (
            SELECT
                source_month,

                first_view IS NOT NULL AS viewed,

                first_view IS NOT NULL
                AND first_cart >= first_view AS added_to_cart,

                first_view IS NOT NULL
                AND first_cart >= first_view
                AND first_purchase >= first_cart AS purchased

            FROM session_events
        )

        SELECT
            source_month,

            COUNT(*) FILTER (
                WHERE viewed
            ) AS view_sessions,

            COUNT(*) FILTER (
                WHERE added_to_cart
            ) AS cart_sessions,

            COUNT(*) FILTER (
                WHERE purchased
            ) AS purchase_sessions,

            ROUND(
                100.0 * COUNT(*) FILTER (
                    WHERE added_to_cart
                )
                / NULLIF(
                    COUNT(*) FILTER (WHERE viewed),
                    0
                ),
                2
            ) AS view_to_cart_pct,

            ROUND(
                100.0 * COUNT(*) FILTER (
                    WHERE purchased
                )
                / NULLIF(
                    COUNT(*) FILTER (WHERE added_to_cart),
                    0
                ),
                2
            ) AS cart_to_purchase_pct,

            ROUND(
                100.0 * COUNT(*) FILTER (
                    WHERE purchased
                )
                / NULLIF(
                    COUNT(*) FILTER (WHERE viewed),
                    0
                ),
                2
            ) AS view_to_purchase_pct

        FROM funnel

        GROUP BY source_month
    """)

    print("monthly_funnel_metrics created.")

    # --------------------------------------------------
    # VERIFY DATABASE
    # --------------------------------------------------

    print("\nVerifying deployment database...")

    tables = con.execute("""
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'main'
        ORDER BY table_name
    """).fetchall()

    print("\nTables created:")

    for (table_name,) in tables:
        row_count = con.execute(
            f'SELECT COUNT(*) FROM "{table_name}"'
        ).fetchone()[0]

        print(f"  {table_name}: {row_count:,} rows")

    overview = con.execute("""
        SELECT *
        FROM overview_metrics
    """).fetchone()

    print("\nOverview verification:")
    print(f"  Total events: {overview[0]:,.0f}")
    print(f"  Observed users: {overview[1]:,.0f}")
    print(f"  Purchase events: {overview[2]:,.0f}")

    funnel = con.execute("""
        SELECT *
        FROM funnel_metrics
    """).fetchone()

    print("\nFunnel verification:")
    print(f"  View sessions: {funnel[0]:,}")
    print(f"  Cart sessions: {funnel[1]:,}")
    print(f"  Purchase sessions: {funnel[2]:,}")

    print("\nDeployment database successfully created.")

finally:
    con.close()
