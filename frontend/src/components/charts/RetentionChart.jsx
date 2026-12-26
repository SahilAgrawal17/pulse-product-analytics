import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

export default function RetentionChart({ data, loading, error }) {
  if (loading) {
    return (
      <div className="flex h-[290px] items-center justify-center text-sm text-slate-400">
        Loading retention data...
      </div>
    )
  }

  if (error) {
    return (
      <div className="flex h-[290px] items-center justify-center text-sm text-red-500">
        Unable to load retention data: {error}
      </div>
    )
  }

  if (!data || data.length === 0) {
    return (
      <div className="flex h-[290px] items-center justify-center text-sm text-slate-400">
        No retention data available.
      </div>
    )
  }

  return (
    <div className="h-[290px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart
          data={data}
          margin={{ top: 10, right: 8, left: -18, bottom: 0 }}
        >
          <defs>
            <linearGradient id="activeGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#6366f1" stopOpacity={0.18} />
              <stop offset="95%" stopColor="#6366f1" stopOpacity={0} />
            </linearGradient>

            <linearGradient id="purchaseGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#10b981" stopOpacity={0.16} />
              <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
            </linearGradient>
          </defs>

          <CartesianGrid
            stroke="#eef0f5"
            strokeDasharray="4 4"
            vertical={false}
          />

          <XAxis
            dataKey="cohortMonth"
            axisLine={false}
            tickLine={false}
            tick={{ fill: '#94a3b8', fontSize: 12 }}
            dy={10}
          />

          <YAxis
            axisLine={false}
            tickLine={false}
            tick={{ fill: '#94a3b8', fontSize: 11 }}
            tickFormatter={(value) => `${value}%`}
          />

          <Tooltip
            contentStyle={{
              border: '1px solid #e2e8f0',
              borderRadius: 12,
              fontSize: 12,
            }}
            formatter={(value, name) => [
              `${Number(value).toFixed(2)}%`,
              name === 'activeRetention'
                ? 'Active retention'
                : 'Purchase retention',
            ]}
          />

          <Area
            type="monotone"
            dataKey="activeRetention"
            stroke="#6366f1"
            strokeWidth={2.5}
            fill="url(#activeGradient)"
            dot={false}
          />

          <Area
            type="monotone"
            dataKey="purchaseRetention"
            stroke="#10b981"
            strokeWidth={2.5}
            fill="url(#purchaseGradient)"
            dot={false}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}