
import express from 'express'
import { query } from '../db.js'

const router = express.Router()

router.get('/', async (req, res) => {
  try {
    const rows = await query(`
      SELECT
        strftime(
          CAST(cohort_month AS DATE),
          '%b'
        ) AS cohort_month,

        MAX(
          CASE
            WHEN retention_type = 'active'
            THEN retention_pct
          END
        ) AS active_retention,

        MAX(
          CASE
            WHEN retention_type = 'purchase'
            THEN retention_pct
          END
        ) AS purchase_retention

      FROM retention_metrics

      WHERE months_since_first_seen = 1

      GROUP BY cohort_month, CAST(cohort_month AS DATE)

      ORDER BY CAST(cohort_month AS DATE)
    `)

    res.json({
      success: true,
      data: rows.map((row) => ({
        cohortMonth: row.cohort_month,
        activeRetention: row.active_retention,
        purchaseRetention: row.purchase_retention,
      })),
    })
  } catch (error) {
    console.error('Retention API error:', error)

    res.status(500).json({
      success: false,
      message: 'Unable to retrieve retention analytics.',
    })
  }
})

export default router
