// MetricChip.tsx
export function MetricChip({ label, value }: { label: string; value: string }) {
  return <div className="bg-surface2 rounded-md px-3 py-2"><div className="text-xs text-sub">{label}</div><div className="text-xl">{value}</div></div>
}
