// 单镜任务状态徽章（pending/leased/running/succeeded/failed）——与系列 StatusBadge 状态集不同，单独做。
import { JobStatus } from '../api/client'

const MAP: Record<JobStatus, { t: string; c: string; dot?: boolean }> = {
  pending: { t: '排队中', c: 'text-sub border-line' },
  leased: { t: '已分配', c: 'text-info border-info/40' },
  running: { t: '生成中', c: 'text-warn border-warn/40', dot: true },
  succeeded: { t: '已完成', c: 'text-ok border-ok/40' },
  failed: { t: '失败', c: 'text-danger border-danger/40' },
}

export function JobStatusBadge({ status }: { status: JobStatus }) {
  const m = MAP[status] ?? { t: status, c: 'text-sub border-line' }
  return (
    <span className={`inline-flex items-center gap-1.5 text-xs px-2 py-0.5 rounded-full border ${m.c}`}>
      {m.dot && <span className="w-1.5 h-1.5 rounded-full bg-warn animate-pulse" />}
      {m.t}
    </span>
  )
}
