interface TokenCardProps {
  label: string
  value: number | null
  loading: boolean
  format?: (n: number) => string
  note?: string
}

function formatNumber(n: number): string {
  return n.toLocaleString()
}

export default function TokenCard({
  label,
  value,
  loading,
  format = formatNumber,
  note,
}: TokenCardProps) {
  return (
    <div className="bg-surface rounded-card p-4 border border-border">
      <div className="text-xs text-muted mb-1.5 uppercase tracking-wider font-medium">{label}</div>
      {loading ? (
        <div
          className="h-8 w-28 bg-surface-raised animate-pulse motion-reduce:animate-none rounded"
          aria-hidden="true"
          role="presentation"
        />
      ) : (
        <div className="text-2xl font-semibold tabular-nums text-text">
          {value !== null ? format(value) : '—'}
        </div>
      )}
      {note && <div className="text-xs text-muted mt-1.5">{note}</div>}
    </div>
  )
}
