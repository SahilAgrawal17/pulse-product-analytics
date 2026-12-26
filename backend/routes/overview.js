
import express from 'express'
import { query } from '../db.js'

const router = express.Router()

router.get('/', async (req, res) => {
  try {
    const rows = await query(`
      SELECT *
      FROM overview_metrics
    `)

    const result = rows[0]

    res.json({
      success: true,
      data: {
        totalEvents: result.total_events,
        observedUsers: result.observed_users,
        purchaseEvents: result.purchase_events,
        eventDistribution: [
          {
            name: 'Views',
            value: result.view_events,
          },
          {
            name: 'Cart',
            value: result.cart_events,
          },
          {
            name: 'Purchase',
            value: result.purchase_events,
          },
        ],
      },
    })
  } catch (error) {
    console.error('Overview API error:', error)

    res.status(500).json({
      success: false,
      message: 'Unable to retrieve overview analytics.',
    })
  }
})

export default router
