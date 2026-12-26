import { BarChart3 } from 'lucide-react'

export default function ComingSoon({ page }) {
  return (
    <div className="flex min-h-[420px] flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white px-6 text-center">
      <div className="rounded-2xl bg-indigo-50 p-4 text-indigo-600">
        <BarChart3 size={28} />
      </div>

      <h2 className="mt-5 text-lg font-semibold text-slate-900">
        {page}
      </h2>

      <p className="mt-2 max-w-md text-sm leading-6 text-slate-500">
        This section is part of the Pulse roadmap. We'll connect it to the
        underlying DuckDB analytics as we build each module.
      </p>

      <span className="mt-5 rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-500">
        Coming next
      </span>
    </div>
  )
}