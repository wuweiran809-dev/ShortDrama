// StatusBadge.tsx — 状态→中文+色
const MAP: Record<string, { t: string; c: string }> = {
  // 剧集/项目级
  planning: { t: '规划中', c: 'text-sub border-line' },
  generating: { t: '生成中', c: 'text-warn border-warn/40' },
  done: { t: '已完成', c: 'text-ok border-ok/40' },
  // 分镜级(jobs.status)
  pending: { t: '排队中', c: 'text-sub border-line' },
  blocked: { t: '等待中', c: 'text-sub border-line' },
  leased: { t: '生成中', c: 'text-warn border-warn/40' },
  running: { t: '生成中', c: 'text-warn border-warn/40' },
  succeeded: { t: '已完成', c: 'text-ok border-ok/40' },
  failed: { t: '失败', c: 'text-danger border-danger/40' },
  canceled: { t: '已取消', c: 'text-sub border-line' },
  merged: { t: '已合并', c: 'text-ok border-ok/40' },
}
export function StatusBadge({ status }: { status: string }) {
  const m = MAP[status] ?? { t: status, c: 'text-sub border-line' }
  return <span className={`text-xs px-2 py-0.5 rounded-full border ${m.c}`}>{m.t}</span>
}
