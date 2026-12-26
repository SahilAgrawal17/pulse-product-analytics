
import { lazy, Suspense, useState } from 'react'

import Sidebar from './components/layout/Sidebar.jsx'
import Header from './components/layout/Header.jsx'
import ComingSoon from './components/common/ComingSoon.jsx'

import useAnalyticsData from './hooks/useAnalyticsData.js'

const Overview = lazy(() => import('./pages/Overview.jsx'))
const FunnelAnalytics = lazy(() => import('./pages/FunnelAnalytics.jsx'))

function PageLoader() {
  return (
    <div className="flex min-h-[400px] items-center justify-center">
      <div className="text-center">
        <div className="mx-auto h-8 w-8 animate-spin rounded-full border-4 border-slate-200 border-t-blue-600" />
        <p className="mt-4 text-sm text-slate-500">
          Loading page...
        </p>
      </div>
    </div>
  )
}

export default function App() {
  const [activePage, setActivePage] = useState('Overview')
  const [mobileOpen, setMobileOpen] = useState(false)

  const { overview, retention, funnel } = useAnalyticsData()

  function renderPage() {
    switch (activePage) {
      case 'Overview':
        return (
          <Overview
            data={overview.data}
            loading={overview.loading}
            error={overview.error}
            retentionData={retention.data}
            retentionLoading={retention.loading}
            retentionError={retention.error}
            setActivePage={setActivePage}
          />
        )

      case 'Funnel Analytics':
        return (
          <FunnelAnalytics
            data={funnel.data}
            loading={funnel.loading}
            error={funnel.error}
          />
        )

      default:
        return <ComingSoon page={activePage} />
    }
  }

  return (
    <div className="min-h-screen bg-[#f7f8fc] lg:flex">
      <Sidebar
        activePage={activePage}
        setActivePage={setActivePage}
        mobileOpen={mobileOpen}
        setMobileOpen={setMobileOpen}
      />

      <main className="min-w-0 flex-1">
        <Header onMenuClick={() => setMobileOpen(true)} />

        <div className="mx-auto max-w-[1500px] px-4 py-7 sm:px-7 lg:px-9 lg:py-9">
          <Suspense fallback={<PageLoader />}>
            {renderPage()}
          </Suspense>

          <footer className="mt-12 border-t border-slate-200/80 py-6 text-center text-xs text-slate-400">
            Pulse Product Intelligence · E-commerce Behaviour Analysis
          </footer>
        </div>
      </main>
    </div>
  )
}
