// 图片拖拽/选择上传区。受控：把选中的 File 交给 onFile。可显示预览与清除。
import { useRef, useState, DragEvent } from 'react'
import { IconUpload, IconX } from './icons'

export function ImageDropzone({ onFile, preview, onClear, hint }: {
  onFile: (f: File) => void
  preview?: string | null
  onClear?: () => void
  hint?: string
}) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)

  const pick = (f?: File | null) => { if (f && f.type.startsWith('image/')) onFile(f) }
  const onDrop = (e: DragEvent) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files?.[0]) }

  if (preview) {
    return (
      <div className="relative rounded-xl overflow-hidden border border-line bg-surface aspect-[9/16] max-h-56">
        <img src={preview} alt="" className="w-full h-full object-cover" />
        {onClear && (
          <button onClick={onClear} className="absolute top-2 right-2 w-7 h-7 grid place-items-center rounded-lg bg-bg/70 text-ink hover:bg-bg">
            <IconX className="w-4 h-4" />
          </button>
        )}
      </div>
    )
  }

  return (
    <div
      onDragOver={e => { e.preventDefault(); setOver(true) }}
      onDragLeave={() => setOver(false)}
      onDrop={onDrop}
      onClick={() => inputRef.current?.click()}
      className={`cursor-pointer rounded-xl border border-dashed grid place-items-center text-center px-4 py-8 transition-colors ${over ? 'border-brand bg-brand/5' : 'border-line bg-surface hover:border-brand/50'}`}
    >
      <input ref={inputRef} type="file" accept="image/png,image/jpeg,image/webp" className="hidden"
        onChange={e => pick(e.target.files?.[0])} />
      <IconUpload className="w-6 h-6 text-sub mb-2" />
      <div className="text-sm text-ink">点击或拖拽图片到此</div>
      <div className="text-xs text-sub mt-1">{hint ?? 'PNG / JPG / WEBP'}</div>
    </div>
  )
}
