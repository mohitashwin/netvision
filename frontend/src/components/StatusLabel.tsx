/**
 * Status pill: symbol + text label + colour. Never colour alone — the glyph
 * and the word carry the meaning for colour-blind / high-contrast users.
 */

const STATUS_MAP: Record<string, { symbol: string; cls: string }> = {
  ONLINE: { symbol: '●', cls: 'ok' },
  UP: { symbol: '●', cls: 'ok' },
  OFFLINE: { symbol: '■', cls: 'bad' },
  DOWN: { symbol: '■', cls: 'bad' },
  DEGRADED: { symbol: '▲', cls: 'warn' },
  TESTING: { symbol: '◐', cls: 'warn' },
  MAINTENANCE: { symbol: '◆', cls: 'info' },
  DECOMMISSIONED: { symbol: '✕', cls: 'muted' },
  // Alerts (Phase 7)
  WARNING: { symbol: '▲', cls: 'warn' },
  CRITICAL: { symbol: '■', cls: 'bad' },
  OPEN: { symbol: '■', cls: 'bad' },
  ACKNOWLEDGED: { symbol: '◐', cls: 'warn' },
  RECOVERED: { symbol: '●', cls: 'info' },
  RESOLVED: { symbol: '●', cls: 'ok' },
}

export function StatusLabel({ status }: { status: string }) {
  const meta = STATUS_MAP[status] ?? { symbol: '•', cls: 'muted' }
  return (
    <span className={`nv-status nv-status--${meta.cls}`}>
      <span aria-hidden="true" className="nv-status__symbol">
        {meta.symbol}
      </span>
      {status}
    </span>
  )
}

export function statusSymbol(status: string): string {
  return STATUS_MAP[status]?.symbol ?? '•'
}
