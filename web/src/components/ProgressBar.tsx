// ProgressBar.tsx
export function ProgressBar({ done, total }: { done: number; total: number }) {
  const pct = total ? Math.round((done / total) * 100) : 0
  return (
    <div className="w-full">
      <div className="h-1.5 rounded-full bg-surface2 overflow-hidden"><div className="h-full bg-brand" style={{ width: `${pct}%` }} /></div>
      <div className="text-xs text-sub mt-1">{done}/{total} · {pct}%</div>
    </div>
  )
}
