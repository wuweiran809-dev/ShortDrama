// StatusBadge.tsx — 状态→中文+色
const MAP: Record<string, { t: string; c: string }> = {
  planning: { t: '规划中', c: 'text-sub border-line' },
  generating: { t: '生成中', c: 'text-warn border-warn/40' },
  done: { t: '已完成', c: 'text-ok border-ok/40' },
  failed: { t: '失败', c: 'text-info border-line' },
}
export function StatusBadge({ status }: { status: string }) {
  const m = MAP[status] ?? { t: status, c: 'text-sub border-line' }
  return <span className={`text-xs px-2 py-0.5 rounded-full border ${m.c}`}>{m.t}</span>
}
