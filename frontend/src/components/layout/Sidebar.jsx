import {
  Activity,
  CircleHelp,
  Filter,
  LayoutDashboard,
  Lightbulb,
  ShoppingBag,
  Users,
  X,
} from 'lucide-react'

const navigation = [
  { name: 'Overview', icon: LayoutDashboard },
  { name: 'Funnel Analytics', icon: Filter },
  { name: 'Cohort & Retention', icon: Activity },
  { name: 'Customer Segments', icon: Users },
  { name: 'Product Insights', icon: ShoppingBag },
]

export default function Sidebar({
  activePage,
  setActivePage,
  mobileOpen,
  setMobileOpen,
}) {
  function handleNavigation(page) {
    setActivePage(page)
    setMobileOpen(false)
  }

  return (
    <>
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-950/40 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-slate-200 bg-white transition-transform lg:static lg:translate-x-0 ${
          mobileOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex h-[76px] items-center justify-between border-b border-slate-100 px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white">
              <Activity size={21} />
            </div>

            <div>
              <h1 className="text-xl font-bold tracking-tight text-slate-900">
                pulse<span className="text-indigo-600">.</span>
              </h1>

              <p className="text-[10px] font-medium uppercase tracking-[0.18em] text-slate-400">
                Product intelligence
              </p>
            </div>
          </div>

          <button
            className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 lg:hidden"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation"
          >
            <X size={18} />
          </button>
        </div>

        <div className="px-4 pt-7">
          <p className="mb-3 px-3 text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-400">
            Workspace
          </p>

          <nav className="space-y-1">
            {navigation.map((item) => {
              const Icon = item.icon
              const active = activePage === item.name

              return (
                <button
                  key={item.name}
                  onClick={() => handleNavigation(item.name)}
                  className={`flex w-full items-center gap-3 rounded-xl px-3 py-3 text-left text-sm transition ${
                    active
                      ? 'bg-indigo-50 font-semibold text-indigo-700'
                      : 'text-slate-500 hover:bg-slate-50 hover:text-slate-900'
                  }`}
                >
                  <Icon size={18} />
                  <span>{item.name}</span>

                  {active && (
                    <span className="ml-auto h-1.5 w-1.5 rounded-full bg-indigo-600" />
                  )}
                </button>
              )
            })}
          </nav>
        </div>

        <div className="mt-8 px-4">
          <p className="mb-3 px-3 text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-400">
            Product thinking
          </p>

          <button
            onClick={() => handleNavigation('Opportunity Lab')}
            className={`flex w-full items-center gap-3 rounded-xl px-3 py-3 text-left text-sm transition ${
              activePage === 'Opportunity Lab'
                ? 'bg-indigo-50 font-semibold text-indigo-700'
                : 'text-slate-500 hover:bg-slate-50 hover:text-slate-900'
            }`}
          >
            <Lightbulb size={18} />
            Opportunity Lab
          </button>
        </div>

        <div className="mt-auto p-4">
          <div className="rounded-2xl bg-slate-50 p-4">
            <div className="mb-2 flex items-center gap-2 text-slate-700">
              <CircleHelp size={16} />
              <span className="text-xs font-semibold">
                About this project
              </span>
            </div>

            <p className="text-xs leading-5 text-slate-500">
              E-commerce product intelligence built using SQL, DuckDB and
              customer behaviour analytics.
            </p>

            <p className="mt-3 text-[10px] text-slate-400">
              Dataset: Oct 2019 – Apr 2020
            </p>
          </div>
        </div>
      </aside>
    </>
  )
}