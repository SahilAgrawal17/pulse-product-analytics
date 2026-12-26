export default function MetricCard({
  title,
  value,
  subtitle,
  icon: Icon,
  accent,
  loading = false,
}) {
  return (
    <div className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm shadow-slate-100/60">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-sm font-medium text-slate-500">
            {title}
          </p>

          <h3 className="mt-3 text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
            {loading ? 'Loading...' : value}
          </h3>
        </div>

        <div className={`rounded-xl p-3 ${accent}`}>
          <Icon size={20} />
        </div>
      </div>

      <p className="mt-4 text-xs text-slate-400">
        {subtitle}
      </p>
    </div>
  )
}