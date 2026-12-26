
import express from 'express'
import { query } from '../db.js'

const router = express.Router()

router.get('/', async (req, res) => {
  try {
    // -----------------------------------------------
    // 1. OVERALL FUNNEL
    // -----------------------------------------------

    const overallRows = await query(`
      SELECT
        view_sessions,
        cart_sessions,
        purchase_sessions,

        ROUND(
          100.0 * cart_sessions
          / NULLIF(view_sessions, 0),
          2
        ) AS view_to_cart_pct,

        ROUND(
          100.0 * purchase_sessions
          / NULLIF(cart_sessions, 0),
          2
        ) AS cart_to_purchase_pct,

        ROUND(
          100.0 * purchase_sessions
          / NULLIF(view_sessions, 0),
          2
        ) AS view_to_purchase_pct,

        ROUND(
          100.0 * (view_sessions - cart_sessions)
          / NULLIF(view_sessions, 0),
          2
        ) AS view_to_cart_dropoff_pct,

        ROUND(
          100.0 * (cart_sessions - purchase_sessions)
          / NULLIF(cart_sessions, 0),
          2
        ) AS cart_to_purchase_dropoff_pct

      FROM funnel_metrics
    `)

    const overall = overallRows[0]

    // -----------------------------------------------
    // 2. MONTHLY FUNNEL
    // -----------------------------------------------

    const monthlyRows = await query(`
      SELECT
        source_month,
        view_sessions,
        cart_sessions,
        purchase_sessions,
        view_to_cart_pct,
        cart_to_purchase_pct,
        view_to_purchase_pct,

        ROUND(
          100.0 * (view_sessions - cart_sessions)
          / NULLIF(view_sessions, 0),
          2
        ) AS view_to_cart_dropoff_pct,

        ROUND(
          100.0 * (cart_sessions - purchase_sessions)
          / NULLIF(cart_sessions, 0),
          2
        ) AS cart_to_purchase_dropoff_pct

      FROM monthly_funnel_metrics

      ORDER BY source_month
    `)

    // -----------------------------------------------
    // 3. API RESPONSE
    // -----------------------------------------------

    res.json({
      success: true,

      data: {
        overall: {
          viewSessions: Number(overall.view_sessions),
          cartSessions: Number(overall.cart_sessions),
          purchaseSessions: Number(overall.purchase_sessions),

          viewToCartPct: Number(overall.view_to_cart_pct),
          cartToPurchasePct: Number(overall.cart_to_purchase_pct),
          viewToPurchasePct: Number(overall.view_to_purchase_pct),

          viewToCartDropoffPct: Number(overall.view_to_cart_dropoff_pct),
          cartToPurchaseDropoffPct: Number(overall.cart_to_purchase_dropoff_pct),
        },

        monthly: monthlyRows.map((row) => ({
          month: row.source_month,

          viewSessions: Number(row.view_sessions),
          cartSessions: Number(row.cart_sessions),
          purchaseSessions: Number(row.purchase_sessions),

          viewToCartPct: Number(row.view_to_cart_pct),
          cartToPurchasePct: Number(row.cart_to_purchase_pct),
          viewToPurchasePct: Number(row.view_to_purchase_pct),

          viewToCartDropoffPct: Number(row.view_to_cart_dropoff_pct),
          cartToPurchaseDropoffPct: Number(row.cart_to_purchase_dropoff_pct),
        })),
      },
    })

  } catch (error) {
    console.error('Funnel API error:', error)

    res.status(500).json({
      success: false,
      message: 'Unable to retrieve funnel analytics.',
    })
  }
})

export default router
