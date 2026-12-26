
import express from 'express'
import cors from 'cors'

import { initializeDatabase } from './db.js'
import overviewRouter from './routes/overview.js'
import retentionRouter from './routes/retention.js'
import funnelRouter from './routes/funnel.js'

const app = express()

const PORT = process.env.PORT || 3001

const allowedOrigins = (
  process.env.CORS_ORIGIN || 'http://localhost:5173'
)
  .split(',')
  .map((origin) => origin.trim())
  .filter(Boolean)

app.use(
  cors({
    origin: (origin, callback) => {
      // Allow requests without an Origin header, such as server-to-server calls.
      if (!origin || allowedOrigins.includes(origin)) {
        return callback(null, true)
      }

      return callback(new Error(`Origin not allowed by CORS: ${origin}`))
    },
  })
)

app.use(express.json())

app.get('/api/health', (req, res) => {
  res.json({
    success: true,
    message: 'Pulse backend is running.',
  })
})

app.use('/api/overview', overviewRouter)
app.use('/api/retention', retentionRouter)
app.use('/api/funnel', funnelRouter)

async function startServer() {
  try {
    await initializeDatabase()

    app.listen(PORT, () => {
      console.log(`Pulse backend running on port ${PORT}`)
    })
  } catch (error) {
    console.error('Failed to start Pulse backend:', error)
    process.exit(1)
  }
}

startServer()
