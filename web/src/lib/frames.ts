// 秒 → Wan 帧长（复刻后端 app/series.py frames_for）：秒*16+1，clamp 5..81，吸附 4n+1。
// 秒 1→17, 2→33, 3→49, 4→65, 5→81。UI 只暴露秒，提交 length。
export function framesForSeconds(seconds: number): number {
  let f = Math.round(seconds) * 16 + 1
  f = Math.min(Math.max(f, 5), 81)
  return Math.floor((f - 1) / 4) * 4 + 1
}
