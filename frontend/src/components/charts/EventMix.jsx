import {
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
} from 'recharts'

import {
  formatMillions,
  numberFormat,
} from '../../utils/formatters.js'

const EVENT_COLORS = {
  Views: '#6366f1',
  Cart: '#a78bfa',
  Purchase: '#10b981',
}

export default function EventMix({ eventDistribution, loading }) {
  const chartData = (eventDistribution || []).map((item) => ({
    ...item,
    color: EVENT_COLORS[item.name] || '#94a3b8',
  }))

  return (
    <div className="flex flex-col items-center">
      <div className="relative h-[190px] w-full">
        {loading ? (
          <div className="flex h-full items-center justify-center text-sm text-slate-400">
            Loading event data...
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={chartData}
                dataKey="value"
                nameKey="name"
                innerRadius={58}
                outerRadius={82}
                paddingAngle={3}
                stroke="none"
              >
                {chartData.map((entry) => (
                  <Cell key={entry.name} fill={entry.color} />
                ))}
              </Pie>

              <Tooltip
                formatter={(value) => [
                  numberFormat.format(value),
                  'Events',
                ]}
              />
            </PieChart>
          </ResponsiveContainer>
        )}
      </div>

      {!loading && (
        <div className="mt-2 w-full space-y-3">
          {chartData.map((item) => (
            <div
              key={item.name}
              className="flex items-center justify-between"
            >
              <div className="flex items-center gap-2">
                <span
                  className="h-2.5 w-2.5 rounded-full"
                  style={{ backgroundColor: item.color }}
                />

                <span className="text-xs text-slate-500">
                  {item.name}
                </span>
              </div>

              <span className="text-xs font-semibold text-slate-800">
                {formatMillions(item.value)}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}