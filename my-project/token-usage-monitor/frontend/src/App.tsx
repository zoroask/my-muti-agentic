import { useState, useCallback, useEffect, useRef } from 'react'
import FilterBar from './components/FilterBar'
import TokenCard from './components/TokenCard'
import DistributionChart from './components/DistributionChart'
import TokenTable from './components/TokenTable'
import ToastMessage from './components/ToastMessage'
import Checkbox from './components/Checkbox'
import type { SummaryResponse, TabId, TokenRow, ToastData, RefreshResponse } from './types'

const API_BASE = ''
const AUTO_REFRESH_MS = 60_000

const TABS: Array<{ id: TabId; label: string; endpoint: string }> = [
  { id: 'overview', label: 'Overview', endpoint: '/api/summary' },
  { id: 'by-agent', label: 'By Agent', endpoint: '/api/by-agent' },
  { id: 'by-skill', label: 'By Skill', endpoint: '/api/by-skill' },
  { id: 'by-command', label: 'By Command', endpoint: '/api/by-command' },
  { id: 'by-mcp', label: 'By MCP', endpoint: '/api/by-mcp' },
  { id: 'by-model', label: 'By Model', endpoint: '/api/by-model' },
]

interface Filters {
  tab: TabId
  start: string
  end: string
  includeAgents: boolean
}

function getDefaultFilters(): Filters {
  const pad = (n: number) => String(n).padStart(2, '0')
  const fmt = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
  const end = new Date()
  const start = new Date(end)
  start.setDate(start.getDate() - 29)
  return { tab: 'overview', start: fmt(start), end: fmt(end), includeAgents: false }
}

// Local 00:00 of the given day (plus dayOffset days) as a UTC ISO instant.
function localMidnightIso(day: string, dayOffset: number): string | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day)
  if (!match) return null
  const year = Number(match[1])
  const month = Number(match[2]) - 1
  const date = Number(match[3])

  // setFullYear keeps years below 100 from being read as 19xx.
  const build = (offset: number) => {
    const result = new Date(year, month, date + offset)
    result.setFullYear(year, month, date + offset)
    result.setHours(0, 0, 0, 0)
    return result
  }

  const picked = build(0)
  if (picked.getMonth() !== month || picked.getDate() !== date) return null

  const bound = build(dayOffset)
  const utcYear = bound.getUTCFullYear()
  return utcYear >= 1 && utcYear <= 9999 ? bound.toISOString() : null
}

function buildQuery({ tab, start, end, includeAgents }: Filters): string {
  const params = new URLSearchParams()
  const from = localMidnightIso(start, 0)
  const to = localMidnightIso(end, 1)
  if (from) params.set('start', from)
  if (to) params.set('end', to)
  if (tab === 'by-command' && includeAgents) params.set('include_agents', 'true')
  return params.toString()
}

function withCategoryLabel(row: TokenRow): TokenRow {
  const name = row.category === 'main_session' ? 'main session' : `${row.name} (${row.category})`
  return { ...row, name }
}

function formatUsd(value: number): string {
  return value.toLocaleString('en-US', { style: 'currency', currency: 'USD' })
}

export default function App() {
  const [filters, setFilters] = useState<Filters>(getDefaultFilters)
  const [data, setData] = useState<SummaryResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [refreshing, setRefreshing] = useState(false)
  const [autoRefresh, setAutoRefresh] = useState(false)
  const [toasts, setToasts] = useState<ToastData[]>([])

  const filtersRef = useRef(filters)
  const requestSeqRef = useRef(0)
  const abortRef = useRef<AbortController | null>(null)
  const refreshInFlightRef = useRef(false)
  const toastIdRef = useRef(0)
  const autoReportRef = useRef<string | null>(null)
  const datesPickedRef = useRef(false)

  const addToast = useCallback((variant: ToastData['variant'], message: string) => {
    toastIdRef.current += 1
    const id = String(toastIdRef.current)
    setToasts(prev => [...prev, { id, variant, message }])
  }, [])

  const removeToast = useCallback((id: string) => {
    setToasts(prev => prev.filter(t => t.id !== id))
  }, [])

  // Resolves to null on success, a message on failure, undefined if a newer request replaced it.
  const loadData = useCallback(async (silent: boolean): Promise<string | null | undefined> => {
    const current = filtersRef.current
    const endpoint = TABS.find(t => t.id === current.tab)?.endpoint
    if (!endpoint) return undefined

    requestSeqRef.current += 1
    const seq = requestSeqRef.current
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller

    if (!silent) {
      setLoading(true)
      setError(null)
    }

    try {
      const res = await fetch(`${API_BASE}${endpoint}?${buildQuery(current)}`, {
        signal: controller.signal,
      })
      if (!res.ok) throw new Error(`Server error: ${res.status}`)
      const json: SummaryResponse = await res.json()
      if (seq !== requestSeqRef.current) return undefined
      setData(json)
      setError(null)
      setLoading(false)
      return null
    } catch (err) {
      if (seq !== requestSeqRef.current) return undefined
      const message = err instanceof Error ? err.message : 'Failed to load data'
      setError(message)
      setData(null)
      setLoading(false)
      return message
    }
  }, [])

  useEffect(() => {
    void loadData(false)
    return () => {
      requestSeqRef.current += 1
      abortRef.current?.abort()
    }
  }, [loadData])

  // Until the user picks a date, "the last 30 days" moves on when midnight passes.
  const withCurrentDates = useCallback((current: Filters): Filters => {
    const { start, end } = getDefaultFilters()
    return datesPickedRef.current || end === current.end ? current : { ...current, start, end }
  }, [])

  const applyFilters = useCallback(
    (patch: Partial<Filters>) => {
      if (patch.start !== undefined || patch.end !== undefined) datesPickedRef.current = true
      const next = withCurrentDates({ ...filtersRef.current, ...patch })
      filtersRef.current = next
      setFilters(next)
      void loadData(false)
    },
    [loadData, withCurrentDates],
  )

  const runRefresh = useCallback(
    async (manual: boolean) => {
      if (refreshInFlightRef.current) {
        if (manual) addToast('warning', 'A refresh is already running.')
        return
      }
      refreshInFlightRef.current = true
      if (manual) setRefreshing(true)

      // Automatic runs show a given problem once, until it changes or clears.
      const reportAuto = (variant: ToastData['variant'], message: string) => {
        if (autoReportRef.current === message) return
        autoReportRef.current = message
        addToast(variant, message)
      }

      try {
        const res = await fetch(`${API_BASE}/api/refresh`, { method: 'POST' })
        if (!res.ok) throw new Error(`Server error: ${res.status}`)
        const json: RefreshResponse = await res.json()

        if (json.status === 'busy') {
          if (manual) addToast('warning', 'Another scan is already running. Try again shortly.')
          return
        }

        if (manual) {
          autoReportRef.current = null
          if (json.status === 'ok') {
            addToast('success', `Refresh complete. ${json.sessions_scanned} sessions scanned.`)
          } else {
            addToast(
              'warning',
              `Refresh partial. ${json.sessions_scanned} sessions scanned, ${json.errors.length} error(s).`,
            )
          }
        }

        const next = withCurrentDates(filtersRef.current)
        if (next !== filtersRef.current) {
          filtersRef.current = next
          setFilters(next)
        }

        const loadError = await loadData(!manual)

        if (!manual && loadError !== undefined) {
          if (loadError !== null) {
            reportAuto('error', `Auto-refresh failed: ${loadError}`)
          } else if (json.status === 'partial') {
            reportAuto('warning', `Auto-refresh partial: ${json.errors.length} error(s).`)
          } else {
            autoReportRef.current = null
          }
        }
      } catch (err) {
        const message = err instanceof Error ? err.message : 'Refresh failed'
        if (manual) addToast('error', message)
        else reportAuto('error', `Auto-refresh failed: ${message}`)
      } finally {
        refreshInFlightRef.current = false
        if (manual) setRefreshing(false)
      }
    },
    [addToast, loadData, withCurrentDates],
  )

  useEffect(() => {
    if (!autoRefresh) return
    autoReportRef.current = null
    let cancelled = false
    let timer: number | undefined
    const schedule = () => {
      timer = window.setTimeout(async () => {
        await runRefresh(false)
        if (!cancelled) schedule()
      }, AUTO_REFRESH_MS)
    }
    schedule()
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [autoRefresh, runRefresh])

  const isOverview = filters.tab === 'overview'
  const rows = data ? (isOverview ? data.rows.map(withCategoryLabel) : data.rows) : null

  return (
    <div className="min-h-screen bg-bg text-text font-sans">
      <header className="flex flex-wrap items-center justify-between gap-3 px-6 py-3 border-b border-border bg-surface">
        <h1 className="text-lg font-semibold tracking-tight">Token Usage Monitor</h1>
        <div className="flex items-center gap-4">
          <Checkbox label="Auto-refresh (60 s)" checked={autoRefresh} onChange={setAutoRefresh} />
          <button
            onClick={() => void runRefresh(true)}
            disabled={refreshing || loading}
            className="px-4 py-1.5 bg-accent hover:bg-accent-hover disabled:opacity-50 disabled:cursor-not-allowed rounded-btn text-sm font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-accent focus:ring-offset-2 focus:ring-offset-bg"
          >
            {refreshing ? 'Refreshing…' : 'Refresh'}
          </button>
        </div>
      </header>

      <nav
        role="tablist"
        aria-label="Dashboard views"
        className="flex flex-wrap border-b border-border bg-surface px-6"
      >
        {TABS.map(tab => (
          <button
            key={tab.id}
            role="tab"
            aria-selected={filters.tab === tab.id}
            onClick={() => applyFilters({ tab: tab.id })}
            className={`px-4 py-2.5 text-sm font-medium border-b-2 -mb-px whitespace-nowrap transition-colors focus:outline-none focus:ring-2 focus:ring-accent focus:ring-inset ${
              filters.tab === tab.id
                ? 'border-accent text-accent'
                : 'border-transparent text-muted hover:text-text hover:border-surface-raised'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </nav>

      <main className="px-6 py-4 space-y-4">
        <FilterBar
          startDate={filters.start}
          endDate={filters.end}
          onDateChange={(start, end) => applyFilters({ start, end })}
          disabled={refreshing}
        />

        {filters.tab === 'by-command' && (
          <Checkbox
            label="Include agents started by the command (approximate)"
            checked={filters.includeAgents}
            onChange={includeAgents => applyFilters({ includeAgents })}
          />
        )}

        <div className="grid grid-cols-4 gap-3">
          <TokenCard label="Input Tokens" value={data?.total.input ?? null} loading={loading} />
          <TokenCard label="Output Tokens" value={data?.total.output ?? null} loading={loading} />
          <TokenCard label="Cache Read" value={data?.total.cache_read ?? null} loading={loading} />
          <TokenCard label="Cache Write" value={data?.total.cache_write ?? null} loading={loading} />
          {isOverview && (
            <TokenCard
              label="Estimated cost"
              value={data?.cost_usd ?? null}
              loading={loading}
              format={formatUsd}
              note="whole sessions, counted on their last day"
            />
          )}
        </div>

        <DistributionChart rows={rows} loading={loading} error={error} />

        <TokenTable rows={rows} loading={loading} error={error} />
      </main>

      <div className="fixed bottom-4 right-4 space-y-2 z-50">
        {toasts.map(toast => (
          <ToastMessage
            key={toast.id}
            id={toast.id}
            variant={toast.variant}
            message={toast.message}
            onDismiss={removeToast}
          />
        ))}
      </div>
    </div>
  )
}
