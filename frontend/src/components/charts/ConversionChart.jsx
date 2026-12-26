import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import {
  formatMonth,
  formatPercentage,
} from '../../utils/formatters.js'

export default function ConversionChart({ data }) {
  const chartData = data.map((item) => ({
    ...item,
    displayMonth: formatMonth(item.month),
  }))

  return (
    <div className="h-[320px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart
          data={chartData}
          margin={{ top: 12, right: 12, left: -18, bottom: 0 }}
        >
          <defs>
            <linearGradient id="viewCartGradient" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#6366f1" stopOpacity={0.16} />
              <stop offset="95%" stopColor="#6366f1" stopOpacity={0} />
            </linearGradient>

            <linearGradient
              id="cartPurchaseGradient"
              x1="0"
              y1="0"
              x2="0"
              y2="1"
            >
              <stop offset="0%" stopColor="#10b981" stopOpacity={0.14} />
              <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
            </linearGradient>
          </defs>

          <CartesianGrid
            stroke="#eef0f5"
            strokeDasharray="4 4"
            vertical={false}
          />

          <XAxis
            dataKey="displayMonth"
            axisLine={false}
            tickLine={false}
            tick={{ fill: '#94a3b8', fontSize: 11 }}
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
              formatPercentage(value),
              name === 'viewToCartPct'
                ? 'View to cart'
                : name === 'cartToPurchasePct'
                  ? 'Cart to purchase'
                  : 'View to purchase',
            ]}
          />

          <Area
            type="monotone"
            dataKey="viewToCartPct"
            name="viewToCartPct"
            stroke="#6366f1"
            strokeWidth={2.5}
            fill="url(#viewCartGradient)"
            dot={{ r: 3, fill: '#6366f1' }}
            activeDot={{ r: 5 }}
          />

          <Area
            type="monotone"
            dataKey="cartToPurchasePct"
            name="cartToPurchasePct"
            stroke="#10b981"
            strokeWidth={2.5}
            fill="url(#cartPurchaseGradient)"
            dot={{ r: 3, fill: '#10b981' }}
            activeDot={{ r: 5 }}
          />

          <Area
            type="monotone"
            dataKey="viewToPurchasePct"
            name="viewToPurchasePct"
            stroke="#f59e0b"
            strokeWidth={2}
            fill="none"
            dot={{ r: 3, fill: '#f59e0b' }}
            activeDot={{ r: 5 }}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}