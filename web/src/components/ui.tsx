// 通用 UI 基元：Spinner / EmptyState / Field / Select / Slider / SegToggle / Button。
// 全部只用设计令牌色，保持一致观感。
import { ReactNode, SelectHTMLAttributes, InputHTMLAttributes, TextareaHTMLAttributes, ButtonHTMLAttributes } from 'react'
import { IconChevronDown } from './icons'

export function Spinner({ className = 'w-5 h-5' }: { className?: string }) {
  return (
    <svg className={`animate-spin text-brand ${className}`} viewBox="0 0 24 24" fill="none">
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity="0.2" strokeWidth="3" />
      <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
    </svg>
  )
}

export function EmptyState({ icon, title, hint, action }: { icon?: ReactNode; title: string; hint?: string; action?: ReactNode }) {
  return (
    <div className="text-center py-16 px-6">
      {icon && <div className="mx-auto mb-4 w-12 h-12 grid place-items-center text-sub">{icon}</div>}
      <div className="text-ink font-medium">{title}</div>
      {hint && <div className="text-sub text-sm mt-1">{hint}</div>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}

export function Field({ label, hint, children, className = '' }: { label: string; hint?: string; children: ReactNode; className?: string }) {
  return (
    <label className={`block ${className}`}>
      <div className="flex items-baseline justify-between mb-1.5">
        <span className="text-xs text-sub uppercase tracking-wide">{label}</span>
        {hint && <span className="text-xs text-sub tabular-nums">{hint}</span>}
      </div>
      {children}
    </label>
  )
}

const inputCls = 'w-full bg-surface border border-line rounded-xl px-3.5 py-2.5 text-sm text-ink placeholder:text-sub focus:border-brand outline-none transition-colors'

export function TextInput(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={`${inputCls} ${props.className ?? ''}`} />
}

export function TextArea(props: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...props} className={`${inputCls} resize-none leading-relaxed ${props.className ?? ''}`} />
}

export function Select({ children, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <div className="relative">
      <select {...props} className={`${inputCls} appearance-none pr-9 ${props.className ?? ''}`}>{children}</select>
      <IconChevronDown className="w-4 h-4 absolute right-3 top-1/2 -translate-y-1/2 text-sub pointer-events-none" />
    </div>
  )
}

export function Slider({ value, min, max, step = 1, onChange, suffix }: { value: number; min: number; max: number; step?: number; onChange: (v: number) => void; suffix?: string }) {
  return (
    <div className="flex items-center gap-3">
      <input type="range" min={min} max={max} step={step} value={value}
        onChange={e => onChange(Number(e.target.value))}
        className="flex-1 h-1.5 rounded-full appearance-none bg-line accent-brand cursor-pointer" />
      <span className="text-sm text-ink tabular-nums w-14 text-right">{value}{suffix}</span>
    </div>
  )
}

export function SegToggle<T extends string>({ value, options, onChange }: { value: T; options: { value: T; label: string }[]; onChange: (v: T) => void }) {
  return (
    <div className="inline-flex p-1 bg-surface border border-line rounded-xl">
      {options.map(o => (
        <button key={o.value} onClick={() => onChange(o.value)}
          className={`px-4 py-1.5 rounded-lg text-sm font-medium transition-colors ${value === o.value ? 'bg-brand text-white' : 'text-sub hover:text-ink'}`}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function Button({ variant = 'primary', loading, children, ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'ghost'; loading?: boolean }) {
  const base = 'inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-sm font-medium transition-colors disabled:opacity-40 disabled:cursor-not-allowed'
  const styles = variant === 'primary'
    ? 'bg-brand text-white hover:bg-brand2'
    : 'bg-surface2 text-sub border border-line hover:text-ink hover:border-brand/50'
  return (
    <button {...props} disabled={props.disabled || loading} className={`${base} ${styles} ${props.className ?? ''}`}>
      {loading && <Spinner className="w-4 h-4 text-current" />}
      {children}
    </button>
  )
}

export function Chip({ active, children, onClick }: { active?: boolean; children: ReactNode; onClick?: () => void }) {
  return (
    <button onClick={onClick}
      className={`px-3 py-1.5 rounded-lg text-sm border transition-colors ${active ? 'bg-brand/15 text-brand border-brand/40' : 'bg-surface text-sub border-line hover:text-ink hover:border-brand/40'}`}>
      {children}
    </button>
  )
}
