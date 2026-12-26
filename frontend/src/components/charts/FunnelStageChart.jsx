import { formatNumber, formatPercentage } from '../../utils/formatters.js'

function FunnelStage({ label, sessions, percentage, color, width }) {
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm font-semibold text-slate-700">
          {label}
        </span>

        <div className="text-right">
          <span className="text-sm font-bold text-slate-900">
            {formatNumber(sessions)}
          </span>

          <span className="ml-2 text-xs text-slate-400">
            ({formatPercentage(percentage)})
          </span>
        </div>
      </div>

      <div className="h-11 w-full overflow-hidden rounded-lg bg-slate-100">
        <div
          className="h-full rounded-lg transition-all duration-500"
          style={{
            width: `${Math.max(width, 1)}%`,
            backgroundColor: color,
          }}
        />
      </div>
    </div>
  )
}

export default function FunnelStageChart({ overall }) {
  if (!overall) return null

  const stages = [
    {
      label: 'Viewed product',
      sessions: overall.viewSessions,
      percentage: 100,
      color: '#6366f1',
      width: 100,
    },
    {
      label: 'Added to cart',
      sessions: overall.cartSessions,
      percentage: overall.viewToCartPct,
      color: '#8b5cf6',
      width: overall.viewToCartPct,
    },
    {
      label: 'Purchased',
      sessions: overall.purchaseSessions,
      percentage: overall.viewToPurchasePct,
      color: '#10b981',
      width: overall.viewToPurchasePct,
    },
  ]

  return (
    <div className="space-y-6">
      {stages.map((stage) => (
        <FunnelStage key={stage.label} {...stage} />
      ))}
    </div>
  )
}