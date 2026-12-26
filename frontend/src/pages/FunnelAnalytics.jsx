import {
  Activity,
  ChevronDown,
  Lightbulb,
  ShoppingBag,
  TrendingDown,
  TrendingUp,
} from 'lucide-react'

import MetricCard from '../components/common/MetricCard.jsx'
import FunnelStageChart from '../components/charts/FunnelStageChart.jsx'
import ConversionChart from '../components/charts/ConversionChart.jsx'

import {
  formatMillions,
  formatMonth,
  formatPercentage,
} from '../utils/formatters.js'

export default function FunnelAnalytics({ data, loading, error }) {
  if (loading) {
    return (
      <div className="flex min-h-[420px] items-center justify-center rounded-2xl border border-slate-200 bg-white text-sm text-slate-400">
        Loading funnel analytics...
      </div>
    )
  }

  if (error) {
    return (
      <div className="rounded-2xl border border-red-200 bg-red-50 p-5 text-sm text-red-700">
        Unable to load funnel analytics: {error}
      </div>
    )
  }

  if (!data?.overall || !data?.monthly?.length) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-400">
        No funnel data available.
      </div>
    )
  }

  const overall = data.overall
  const latestMonth = data.monthly[data.monthly.length - 1]
  const previousMonth = data.monthly[data.monthly.length - 2]

  const viewToCartChange = previousMonth
    ? latestMonth.viewToCartPct - previousMonth.viewToCartPct
    : 0

  const cartToPurchaseChange = previousMonth
    ? latestMonth.cartToPurchasePct - previousMonth.cartToPurchasePct
    : 0

  return (
    <>
      <div className="mb-7">
        <p className="text-sm text-slate-400">
          Workspace / Funnel Analytics
        </p>

        <div className="mt-2 flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
              Understand the purchase journey.
            </h2>

            <p className="mt-2 text-sm text-slate-500">
              Track how browsing sessions progress from product views to
              purchases.
            </p>
          </div>

          <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-500 shadow-sm">
            <Activity size={15} className="text-indigo-500" />
            Oct 2019 – Apr 2020
            <ChevronDown size={14} />
          </div>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <MetricCard
          title="View to cart"
          value={formatPercentage(overall.viewToCartPct)}
          subtitle="Share of view sessions that reached cart"
          icon={ShoppingBag}
          accent="bg-indigo-50 text-indigo-600"
        />

        <MetricCard
          title="Cart to purchase"
          value={formatPercentage(overall.cartToPurchasePct)}
          subtitle="Share of cart sessions that reached purchase"
          icon={TrendingUp}
          accent="bg-emerald-50 text-emerald-600"
        />

        <MetricCard
          title="View to purchase"
          value={formatPercentage(overall.viewToPurchasePct)}
          subtitle="Share of view sessions that reached purchase"
          icon={Activity}
          accent="bg-amber-50 text-amber-600"
        />
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-[1.2fr_1fr]">
        <section className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm shadow-slate-100/60">
          <div>
            <h3 className="font-semibold text-slate-900">
              Overall session funnel
            </h3>

            <p className="mt-1 text-xs text-slate-400">
              Number of sessions progressing through each stage
            </p>
          </div>

          <div className="mt-7">
            <FunnelStageChart overall={overall} />
          </div>

          <div className="mt-6 grid gap-3 border-t border-slate-100 pt-5 sm:grid-cols-2">
            <div className="rounded-xl bg-slate-50 p-4">
              <p className="text-xs text-slate-500">
                View to cart drop-off
              </p>

              <p className="mt-2 text-xl font-bold text-slate-900">
                {formatPercentage(overall.viewToCartDropoffPct)}
              </p>
            </div>

            <div className="rounded-xl bg-slate-50 p-4">
              <p className="text-xs text-slate-500">
                Cart to purchase drop-off
              </p>

              <p className="mt-2 text-xl font-bold text-slate-900">
                {formatPercentage(overall.cartToPurchaseDropoffPct)}
              </p>
            </div>
          </div>
        </section>

        <section className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm shadow-slate-100/60">
          <h3 className="font-semibold text-slate-900">
            Funnel interpretation
          </h3>

          <p className="mt-1 text-xs text-slate-400">
            What the overall numbers suggest
          </p>

          <div className="mt-6 space-y-5">
            <div>
              <div className="flex items-center gap-2 text-indigo-600">
                <TrendingDown size={17} />

                <p className="text-sm font-semibold">
                  Largest loss: View to cart
                </p>
              </div>

              <p className="mt-2 text-sm leading-6 text-slate-500">
                88.22% of view sessions do not reach the cart stage. This is
                the largest conversion gap in the observed journey.
              </p>
            </div>

            <div className="border-t border-slate-100 pt-5">
              <div className="flex items-center gap-2 text-emerald-600">
                <TrendingUp size={17} />

                <p className="text-sm font-semibold">
                  Cart progression
                </p>
              </div>

              <p className="mt-2 text-sm leading-6 text-slate-500">
                46.10% of cart sessions reach the purchase stage. Checkout
                progression is another potential area to investigate.
              </p>
            </div>

            <div className="border-t border-slate-100 pt-5">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                Important limitation
              </p>

              <p className="mt-2 text-sm leading-6 text-slate-500">
                These are session-level transitions based on event timestamps.
                They do not establish why users drop off, and purchase sessions
                are not necessarily unique orders.
              </p>
            </div>
          </div>
        </section>
      </div>

      <section className="mt-6 rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm shadow-slate-100/60">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 className="font-semibold text-slate-900">
              Monthly conversion trends
            </h3>

            <p className="mt-1 text-xs text-slate-400">
              Percentage of sessions progressing between funnel stages
            </p>
          </div>

          <div className="flex flex-wrap gap-3 text-[11px]">
            <span className="flex items-center gap-1.5 text-slate-500">
              <span className="h-2 w-2 rounded-full bg-indigo-500" />
              View to cart
            </span>

            <span className="flex items-center gap-1.5 text-slate-500">
              <span className="h-2 w-2 rounded-full bg-emerald-500" />
              Cart to purchase
            </span>

            <span className="flex items-center gap-1.5 text-slate-500">
              <span className="h-2 w-2 rounded-full bg-amber-500" />
              View to purchase
            </span>
          </div>
        </div>

        <div className="mt-5">
          <ConversionChart data={data.monthly} />
        </div>
      </section>

      <section className="mt-6 rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm shadow-slate-100/60">
        <div>
          <h3 className="font-semibold text-slate-900">
            Monthly funnel performance
          </h3>

          <p className="mt-1 text-xs text-slate-400">
            Session volumes and conversion rates by month
          </p>
        </div>

        <div className="mt-5 overflow-x-auto">
          <table className="w-full min-w-[760px] text-left text-sm">
            <thead>
              <tr className="border-b border-slate-100 text-xs text-slate-400">
                <th className="pb-3 pr-4 font-medium">Month</th>
                <th className="px-3 pb-3 text-right font-medium">Views</th>
                <th className="px-3 pb-3 text-right font-medium">Cart</th>
                <th className="px-3 pb-3 text-right font-medium">Purchases</th>
                <th className="px-3 pb-3 text-right font-medium">View → Cart</th>
                <th className="px-3 pb-3 text-right font-medium">
                  Cart → Purchase
                </th>
                <th className="pb-3 pl-3 text-right font-medium">Overall</th>
              </tr>
            </thead>

            <tbody>
              {data.monthly.map((row) => (
                <tr
                  key={row.month}
                  className="border-b border-slate-50 last:border-0"
                >
                  <td className="py-4 pr-4 font-semibold text-slate-700">
                    {formatMonth(row.month)}
                  </td>

                  <td className="px-3 py-4 text-right text-slate-600">
                    {formatMillions(row.viewSessions)}
                  </td>

                  <td className="px-3 py-4 text-right text-slate-600">
                    {formatMillions(row.cartSessions)}
                  </td>

                  <td className="px-3 py-4 text-right text-slate-600">
                    {formatMillions(row.purchaseSessions)}
                  </td>

                  <td className="px-3 py-4 text-right font-semibold text-indigo-600">
                    {formatPercentage(row.viewToCartPct)}
                  </td>

                  <td className="px-3 py-4 text-right font-semibold text-emerald-600">
                    {formatPercentage(row.cartToPurchasePct)}
                  </td>

                  <td className="py-4 pl-3 text-right font-semibold text-slate-800">
                    {formatPercentage(row.viewToPurchasePct)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="mt-6 rounded-2xl border border-indigo-100 bg-indigo-50/60 p-5">
        <div className="flex items-start gap-3">
          <div className="rounded-xl bg-white p-2.5 text-indigo-600">
            <Lightbulb size={19} />
          </div>

          <div>
            <h3 className="font-semibold text-slate-900">
              A trend worth investigating
            </h3>

            <p className="mt-2 text-sm leading-6 text-slate-600">
              From March to April, view-to-cart conversion increased by{' '}
              <strong>
                {viewToCartChange.toFixed(2)} percentage points
              </strong>
              , while cart-to-purchase conversion{' '}
              {cartToPurchaseChange >= 0 ? 'increased' : 'decreased'} by{' '}
              <strong>
                {Math.abs(cartToPurchaseChange).toFixed(2)} percentage points
              </strong>
              . This suggests the two funnel stages behaved differently.
              Investigating checkout experience, promotions, availability
              and traffic mix could help explain the change. The data alone
              does not establish the cause.
            </p>
          </div>
        </div>
      </section>
    </>
  )
}