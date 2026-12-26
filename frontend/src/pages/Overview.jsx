import {
  Activity,
  ChevronDown,
  Filter,
  Lightbulb,
  Package,
  ShoppingBag,
  Users,
} from 'lucide-react'

import MetricCard from '../components/common/MetricCard.jsx'
import RetentionChart from '../components/charts/RetentionChart.jsx'
import EventMix from '../components/charts/EventMix.jsx'
import OpportunityCard from '../components/overview/OpportunityCard.jsx'

import { formatMillions } from '../utils/formatters.js'

export default function Overview({
  data,
  loading,
  error,
  retentionData,
  retentionLoading,
  retentionError,
  setActivePage,
}) {
  const quickLinks = [
    {
      title: 'Funnel analytics',
      subtitle: 'Understand the purchase journey',
      description: 'Explore browsing, cart activity and purchase behaviour.',
      icon: Filter,
      color: 'text-indigo-600',
      page: 'Funnel Analytics',
    },
    {
      title: 'Customer intelligence',
      subtitle: 'Understand customer value',
      description: 'Explore customer cohorts, retention and RFM segments.',
      icon: Users,
      color: 'text-violet-600',
      page: 'Customer Segments',
    },
    {
      title: 'Product opportunities',
      subtitle: 'Turn insights into action',
      description:
        'Translate customer behaviour into product hypotheses and experiments.',
      icon: Lightbulb,
      color: 'text-emerald-600',
      page: 'Opportunity Lab',
    },
  ]

  return (
    <>
      <div className="mb-7">
        <p className="text-sm text-slate-400">
          Workspace / Overview
        </p>

        <div className="mt-2 flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
              Good insights start here.
            </h2>

            <p className="mt-2 text-sm text-slate-500">
              Your e-commerce performance and customer intelligence at a glance.
            </p>
          </div>

          <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs text-slate-500 shadow-sm">
            <Activity size={15} className="text-indigo-500" />
            Oct 2019 – Apr 2020
            <ChevronDown size={14} />
          </div>
        </div>
      </div>

      {error && (
        <div className="mb-5 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          Unable to load live dashboard data: {error}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          title="Total events"
          value={data ? formatMillions(data.totalEvents) : '—'}
          subtitle="Recorded browsing and purchase activity"
          icon={Activity}
          accent="bg-indigo-50 text-indigo-600"
          loading={loading}
        />

        <MetricCard
          title="Observed users"
          value={data ? formatMillions(data.observedUsers) : '—'}
          subtitle="Distinct users across the dataset"
          icon={Users}
          accent="bg-violet-50 text-violet-600"
          loading={loading}
        />

        <MetricCard
          title="Purchase events"
          value={data ? formatMillions(data.purchaseEvents) : '—'}
          subtitle="Recorded purchase event rows"
          icon={ShoppingBag}
          accent="bg-emerald-50 text-emerald-600"
          loading={loading}
        />

        <MetricCard
          title="Observation period"
          value="7 months"
          subtitle="October 2019 to April 2020"
          icon={Package}
          accent="bg-amber-50 text-amber-600"
        />
      </div>

      <div className="mt-6 grid gap-6 xl:grid-cols-[1.7fr_1fr]">
        <section className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm shadow-slate-100/60">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h3 className="font-semibold text-slate-900">
                Customer retention
              </h3>

              <p className="mt-1 text-xs text-slate-400">
                Month-one retention by first-observed cohort
              </p>
            </div>

            <div className="flex flex-wrap gap-3 text-[11px]">
              <span className="flex items-center gap-1.5 text-slate-500">
                <span className="h-2 w-2 rounded-full bg-indigo-500" />
                Active
              </span>

              <span className="flex items-center gap-1.5 text-slate-500">
                <span className="h-2 w-2 rounded-full bg-emerald-500" />
                Purchase
              </span>
            </div>
          </div>

          <div className="mt-5">
            <RetentionChart
              data={retentionData}
              loading={retentionLoading}
              error={retentionError}
            />
          </div>

          <p className="mt-2 text-[11px] leading-5 text-slate-400">
            M1 retention is calculated as the percentage of each cohort active
            or purchasing in the following month. April is excluded because
            May is outside the observation window.
          </p>
        </section>

        <section className="rounded-2xl border border-slate-200/80 bg-white p-5 shadow-sm shadow-slate-100/60">
          <h3 className="font-semibold text-slate-900">
            Event distribution
          </h3>

          <p className="mt-1 text-xs text-slate-400">
            Live volume of recorded event types
          </p>

          <div className="mt-3">
            <EventMix
              eventDistribution={data?.eventDistribution}
              loading={loading}
            />
          </div>
        </section>
      </div>

      <div className="mt-6">
        <OpportunityCard />
      </div>

      <div className="mt-6 grid gap-4 md:grid-cols-3">
        {quickLinks.map((item) => {
          const Icon = item.icon

          return (
            <button
              key={item.title}
              onClick={() => setActivePage(item.page)}
              className="rounded-2xl border border-slate-200/80 bg-white p-5 text-left transition hover:border-indigo-200 hover:shadow-sm"
            >
              <div className={`flex items-center gap-2 ${item.color}`}>
                <Icon size={18} />
                <span className="text-xs font-semibold">
                  {item.title}
                </span>
              </div>

              <h3 className="mt-3 text-sm font-semibold text-slate-900">
                {item.subtitle}
              </h3>

              <p className="mt-2 text-xs leading-5 text-slate-500">
                {item.description}
              </p>
            </button>
          )
        })}
      </div>
    </>
  )
}