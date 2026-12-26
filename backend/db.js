
import { DuckDBInstance } from '@duckdb/node-api'
import path from 'node:path'
import { access } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'

const currentDirectory = path.dirname(fileURLToPath(import.meta.url))

const isProduction = process.env.NODE_ENV === 'production'

const productionDatabasePath = path.join(
  currentDirectory,
  'data',
  'pulse-deployment.duckdb'
)

const developmentDatabasePath = path.join(
  currentDirectory,
  'pulse.duckdb'
)

const databasePath = isProduction
  ? process.env.PULSE_DATABASE_PATH || productionDatabasePath
  : developmentDatabasePath

const dataDirectory = path.resolve(
  currentDirectory,
  '../data/processed'
)

const monthlyFiles = [
  '2019-10.parquet',
  '2019-11.parquet',
  '2019-12.parquet',
  '2020-01.parquet',
  '2020-02.parquet',
  '2020-03.parquet',
  '2020-04.parquet',
]

const parquetPaths = monthlyFiles.map((file) =>
  path.join(dataDirectory, file)
)

const parquetFileList = parquetPaths
  .map((file) => `'${file.replaceAll("'", "''")}'`)
  .join(', ')

const parquetSource = `read_parquet([${parquetFileList}])`

const monthlyRetentionPath = path.join(
  dataDirectory,
  'monthly_retention.parquet'
)

const purchaseRetentionPath = path.join(
  dataDirectory,
  'purchase_retention.parquet'
)

const requiredTables = [
  'overview_metrics',
  'retention_metrics',
  'funnel_metrics',
  'monthly_funnel_metrics',
]

let instance
let connection
let initializationPromise

function sqlPath(filePath) {
  return `'${filePath.replaceAll("'", "''")}'`
}

async function initializeDevelopmentDatabase() {
  for (const file of parquetPaths) {
    await access(file)
  }

  await access(monthlyRetentionPath)
  await access(purchaseRetentionPath)

  console.log('All development Parquet files found.')

  console.log('Building overview metrics...')

  await connection.runAndReadAll(`
    CREATE TABLE IF NOT EXISTS overview_metrics AS
    SELECT
      CAST(COUNT(*) AS DOUBLE) AS total_events,
      CAST(COUNT(DISTINCT user_id) AS DOUBLE) AS observed_users,
      CAST(COUNT(*) FILTER (WHERE event_type = 'purchase') AS DOUBLE) AS purchase_events,
      CAST(COUNT(*) FILTER (WHERE event_type = 'view') AS DOUBLE) AS view_events,
      CAST(COUNT(*) FILTER (WHERE event_type = 'cart') AS DOUBLE) AS cart_events
    FROM ${parquetSource}
  `)

  console.log('Overview metrics ready.')

  console.log('Building retention metrics...')

  await connection.runAndReadAll(`
    CREATE TABLE IF NOT EXISTS retention_metrics AS
    SELECT
      cohort_month,
      months_since_first_seen,
      cohort_users,
      retained_users AS returning_users,
      retention_pct,
      'active' AS retention_type
    FROM read_parquet(${sqlPath(monthlyRetentionPath)})

    UNION ALL

    SELECT
      cohort_month,
      months_since_first_seen,
      cohort_users,
      purchasing_users AS returning_users,
      purchase_retention_pct AS retention_pct,
      'purchase' AS retention_type
    FROM read_parquet(${sqlPath(purchaseRetentionPath)})
  `)

  console.log('Retention metrics ready.')

  console.log('Building overall funnel metrics...')

  await connection.runAndReadAll(`
    CREATE TABLE IF NOT EXISTS funnel_metrics AS
    WITH session_events AS (
      SELECT
        user_id,
        user_session,
        MIN(event_time) FILTER (WHERE event_type = 'view') AS first_view,
        MIN(event_time) FILTER (WHERE event_type = 'cart') AS first_cart,
        MIN(event_time) FILTER (WHERE event_type = 'purchase') AS first_purchase
      FROM ${parquetSource}
      GROUP BY user_id, user_session
    ),
    funnel AS (
      SELECT
        first_view IS NOT NULL AS viewed,
        first_view IS NOT NULL AND first_cart >= first_view AS added_to_cart,
        first_view IS NOT NULL AND first_cart >= first_view
          AND first_purchase >= first_cart AS purchased
      FROM session_events
    )
    SELECT
      COUNT(*) FILTER (WHERE viewed) AS view_sessions,
      COUNT(*) FILTER (WHERE added_to_cart) AS cart_sessions,
      COUNT(*) FILTER (WHERE purchased) AS purchase_sessions
    FROM funnel
  `)

  console.log('Overall funnel metrics ready.')

  console.log('Building monthly funnel metrics...')

  await connection.runAndReadAll(`
    CREATE TABLE IF NOT EXISTS monthly_funnel_metrics AS
    WITH session_events AS (
      SELECT
        source_month,
        user_id,
        user_session,
        MIN(event_time) FILTER (WHERE event_type = 'view') AS first_view,
        MIN(event_time) FILTER (WHERE event_type = 'cart') AS first_cart,
        MIN(event_time) FILTER (WHERE event_type = 'purchase') AS first_purchase
      FROM ${parquetSource}
      GROUP BY source_month, user_id, user_session
    ),
    funnel AS (
      SELECT
        source_month,
        first_view IS NOT NULL AS viewed,
        first_view IS NOT NULL AND first_cart >= first_view AS added_to_cart,
        first_view IS NOT NULL AND first_cart >= first_view
          AND first_purchase >= first_cart AS purchased
      FROM session_events
    )
    SELECT
      source_month,
      COUNT(*) FILTER (WHERE viewed) AS view_sessions,
      COUNT(*) FILTER (WHERE added_to_cart) AS cart_sessions,
      COUNT(*) FILTER (WHERE purchased) AS purchase_sessions,
      ROUND(
        100.0 * COUNT(*) FILTER (WHERE added_to_cart)
        / NULLIF(COUNT(*) FILTER (WHERE viewed), 0),
        2
      ) AS view_to_cart_pct,
      ROUND(
        100.0 * COUNT(*) FILTER (WHERE purchased)
        / NULLIF(COUNT(*) FILTER (WHERE added_to_cart), 0),
        2
      ) AS cart_to_purchase_pct,
      ROUND(
        100.0 * COUNT(*) FILTER (WHERE purchased)
        / NULLIF(COUNT(*) FILTER (WHERE viewed), 0),
        2
      ) AS view_to_purchase_pct
    FROM funnel
    GROUP BY source_month
  `)

  console.log('Monthly funnel metrics ready.')
}

async function validateProductionDatabase() {
  await access(databasePath)

  const tables = await connection.runAndReadAll(`
    SELECT table_name
    FROM information_schema.tables
    WHERE table_schema = 'main'
  `)

  const existingTables = new Set(
    tables.getRowObjectsJS().map((row) => row.table_name)
  )

  const missingTables = requiredTables.filter(
    (table) => !existingTables.has(table)
  )

  if (missingTables.length > 0) {
    throw new Error(
      `Production database is missing tables: ${missingTables.join(', ')}`
    )
  }

  console.log('Production database validated.')
  console.log(`Database path: ${databasePath}`)
}

async function initialize() {
  console.log(
    `Starting Pulse database in ${isProduction ? 'production' : 'development'} mode.`
  )

  if (isProduction) {
    await access(databasePath)

    instance = await DuckDBInstance.create(
      databasePath,
      { access_mode: 'READ_ONLY' }
    )
  } else {
    instance = await DuckDBInstance.create(databasePath)
  }

  connection = await instance.connect()

  console.log('DuckDB database connected.')

  if (isProduction) {
    await validateProductionDatabase()
  } else {
    await initializeDevelopmentDatabase()
  }
}

export async function initializeDatabase() {
  if (!initializationPromise) {
    initializationPromise = initialize().catch((error) => {
      initializationPromise = undefined
      throw error
    })
  }

  return initializationPromise
}

export async function query(sql) {
  if (!connection) {
    throw new Error('DuckDB connection has not been initialized.')
  }

  const result = await connection.runAndReadAll(sql)

  return result.getRowObjectsJS()
}

export { parquetSource }
