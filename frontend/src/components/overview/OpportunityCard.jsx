import {
  ChevronRight,
  Lightbulb,
} from 'lucide-react'

export default function OpportunityCard() {
  return (
    <div className="relative overflow-hidden rounded-2xl bg-gradient-to-br from-indigo-700 via-indigo-600 to-violet-600 p-6 text-white shadow-lg shadow-indigo-200/50">
      <div className="absolute -right-10 -top-16 h-52 w-52 rounded-full border-[28px] border-white/5" />

      <div className="relative">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.15em] text-indigo-200">
          <Lightbulb size={15} />
          Featured opportunity
        </div>

        <h3 className="mt-4 max-w-xl text-xl font-semibold leading-7">
          Can we encourage Potential loyal customers to purchase again?
        </h3>

        <p className="mt-2 max-w-2xl text-sm leading-6 text-indigo-100">
          73.56% of analysed Potential loyal customer-month transitions had no
          purchase in the following month.
        </p>

        <div className="mt-6 flex flex-wrap items-center gap-4">
          <div>
            <p className="text-3xl font-bold">73.56%</p>
            <p className="mt-1 text-[11px] text-indigo-200">
              No next-month purchase
            </p>
          </div>

          <div className="h-10 w-px bg-white/20" />

          <div>
            <p className="text-3xl font-bold">24 days</p>
            <p className="mt-1 text-[11px] text-indigo-200">
              Median time to next purchase among returners
            </p>
          </div>
        </div>

        <div className="mt-6 inline-flex items-center gap-2 rounded-xl bg-white/15 px-4 py-2 text-xs font-semibold text-white">
          Opportunity under investigation
          <ChevronRight size={15} />
        </div>
      </div>
    </div>
  )
}