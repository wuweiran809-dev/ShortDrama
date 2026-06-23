export type User = { id: number; username: string; role: string }
export type EpisodeStats = Record<string, number>
export type Project = { id: number; name: string; genre?: string; logline?: string; status: string; episode_stats?: EpisodeStats; cover_url?: string | null }
export type ShotStats = Record<string, number>
export type Shot = {
  job_id: number
  shot_no: number
  summary?: string
  dialogue?: string
  speaker?: string
  character_id?: number | null
  status: string
  video_url?: string | null
  needs_lipsync?: number
  error_msg?: string | null
  reason?: string | null
}
export type Episode = {
  id: number
  episode_no: number
  title?: string
  synopsis?: string
  status: string
  n_shots?: number
  video_path?: string
  cover_url?: string | null
  has_audio?: number
  shot_stats?: ShotStats
  shots?: Shot[]
}
export type ProjectDetail = { project: Project; episodes: Episode[] }
export type SeriesIn = { idea: string; name?: string; genre: string; n_episodes: number; shots_per_ep: number; width: number; height: number; shot_seconds: number; steps: number }
export type Character = { id: number; name: string; gender: string; voice: string; visual_desc?: string; ref_asset_id?: number | null; photo_url?: string | null }
export type Voice = { id: string; name: string; gender: string }
export type Lora = { id: number; name: string; kind: string; status: string; size_bytes?: number | null; character_id?: number | null; created_at?: string }
export type AdminUser = { id: number; username: string; role: string; is_active: number }
export type GpuWorker = { worker_id: string; name?: string; gpu_model?: string; status: string; current_job_id?: number | null; age_sec?: number | null; gpu_util?: number | null; vram_used?: number | null; vram_total?: number | null; gpu_temp?: number | null }
export type ActivityEvent = { id: number; status: string; shot_no?: number | null; is_portrait?: number; error_msg?: string | null; worker_id?: string | null; project_name?: string | null; episode_no?: number | null; age_sec?: number | null }
export type QueueGroup = { name: string; project_id?: number | null; count: number; first_pos: number }
export type WorkerSnap = { workers: GpuWorker[]; queue: Record<string, number>; recent?: ActivityEvent[]; queue_breakdown?: QueueGroup[] }

// —— 专业模式（单镜创作台）——
export type JobMode = 't2v' | 'i2v'
export type JobStatus = 'pending' | 'leased' | 'running' | 'succeeded' | 'failed'
export type Preset = {
  id: number; name: string; mode: JobMode
  width: number; height: number; length: number; steps: number
  default_prompt?: string; default_negative?: string; description?: string
}
export type JobIn = {
  mode: JobMode; prompt: string; negative_prompt?: string
  width: number; height: number; length: number; steps: number
  seed?: number; preset_name?: string; input_asset_id?: number
}
export type Job = {
  id: number; status: JobStatus; mode: JobMode; prompt: string
  negative_prompt?: string; width: number; height: number; length: number
  steps: number; seed: number; input_asset_id?: number | null
  result_path?: string | null; duration_s?: number | null; size_bytes?: number | null
  error_msg?: string | null; preset_name?: string | null; created_at?: string; updated_at?: string
  append_to?: number | null; appending?: boolean; can_undo?: boolean
}
export type AssetUploadResult = { id: number; filename: string; type: string }
// —— 改编模式 ——
export type AdaptChar = { name: string; gender: string; desc?: string; file: File }
export type AdaptMeta = { idea: string; name?: string; genre: string; n_episodes: number; shots_per_ep: number; width: number; height: number; shot_seconds: number; steps: number }

async function j<T>(r: Response): Promise<T> {
  if (!r.ok) throw new Error((await r.text()) || `HTTP ${r.status}`)
  return r.json() as Promise<T>
}
const opts = (body?: unknown, method?: string): RequestInit => ({
  method: method ?? (body === undefined ? 'GET' : 'POST'),
  credentials: 'include',
  headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
  body: body === undefined ? undefined : JSON.stringify(body),
})

export const api = {
  login: (username: string, password: string) => fetch('/api/login', opts({ username, password })).then(j<{ user: User }>).then(d => d.user),
  logout: () => fetch('/api/logout', opts({})).then(j<{ ok: boolean }>),
  me: () => fetch('/api/me', opts()).then(j<User>),
  projects: () => fetch('/api/projects', opts()).then(j<Project[]>),
  project: (id: number) => fetch(`/api/projects/${id}`, opts()).then(j<ProjectDetail>),
  createSeries: (b: SeriesIn) => fetch('/api/series', opts(b)).then(j<{ id: number; status: string }>),
  media: (path: string) => `/media/${path}`,

  patchShot: (jobId: number, body: { dialogue?: string; prompt?: string; speaker?: string }) =>
    fetch(`/api/shots/${jobId}`, opts(body, 'PATCH')).then(j<{ ok: boolean }>),

  cancelShot: (jobId: number) =>
    fetch(`/api/shots/${jobId}/cancel`, opts({}, 'POST')).then(j<{ ok: boolean }>),
  cancelProjectQueue: (pid: number) =>
    fetch(`/api/projects/${pid}/cancel-queue`, opts({}, 'POST')).then(j<{ ok: boolean; canceled: number }>),

  regenerateShot: (jobId: number, body?: { seed?: number; prompt?: string }) =>
    fetch(`/api/shots/${jobId}/regenerate`, opts(body ?? {}, 'POST')).then(j<{ ok: boolean }>),

  characters: (projectId: number) =>
    fetch(`/api/projects/${projectId}/characters`, opts()).then(j<Character[]>),

  patchCharacter: (id: number, body: { voice?: string; visual_desc?: string; gender?: string }) =>
    fetch(`/api/characters/${id}`, opts(body, 'PATCH')).then(j<{ ok: boolean }>),

  voices: () => fetch('/api/voices', opts()).then(j<Voice[]>),

  voicePreviewUrl: (id: string): string => `/api/voices/${id}/preview`,

  addCharacter: (projectId: number, body: { name: string; gender: string; voice?: string; visual_desc?: string }) =>
    fetch(`/api/projects/${projectId}/characters`, opts(body)).then(j<Character>),

  deleteCharacter: (id: number) =>
    fetch(`/api/characters/${id}`, opts(undefined, 'DELETE')).then(j<{ ok: boolean }>),

  // —— LoRA：导入 / 列表 / 训练 / 下载 / 删除 ——
  loras: (pid: number) => fetch(`/api/projects/${pid}/loras`, opts()).then(j<Lora[]>),
  importLora: (pid: number, file: File, name?: string) => {
    const fd = new FormData(); fd.append('file', file); if (name) fd.append('name', name)
    return fetch(`/api/projects/${pid}/loras`, { method: 'POST', credentials: 'include', body: fd }).then(j<Lora>)
  },
  trainLora: (pid: number, name: string, character_id?: number) =>
    fetch(`/api/projects/${pid}/loras/train`, opts({ name, character_id })).then(j<Lora>),
  deleteLora: (id: number) =>
    fetch(`/api/loras/${id}`, opts(undefined, 'DELETE')).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return true }),
  loraDownloadUrl: (id: number) => `/api/loras/${id}/download`,

  // —— 专业模式：单镜任务 / 预设 / 资产 ——
  presets: () => fetch('/api/presets', opts()).then(j<Preset[]>),
  createJob: (b: JobIn) => fetch('/api/jobs', opts(b)).then(j<{ id: number }>),
  jobs: (standalone = true, limit = 60) => fetch(`/api/jobs?standalone=${standalone ? 1 : 0}&limit=${limit}`, opts()).then(j<Job[]>),
  job: (id: number) => fetch(`/api/jobs/${id}`, opts()).then(j<Job>),
  retryJob: (id: number) => fetch(`/api/jobs/${id}/retry`, opts({}, 'POST')).then(j<{ ok: boolean }>),

  // 专业模式「原片增长」续接
  appendJob: (id: number, body: { prompt: string; dialogue?: string; voice?: string; seconds?: number; steps?: number; seed?: number }) =>
    fetch(`/api/jobs/${id}/append`, opts(body)).then(j<{ segment_id: number; source_id: number }>),
  undoAppend: (id: number) =>
    fetch(`/api/jobs/${id}/undo-append`, opts({}, 'POST')).then(j<{ ok: boolean }>),
  suggestPrompt: (id: number) =>
    fetch(`/api/jobs/${id}/suggest-prompt`, opts({}, 'POST')).then(j<{ prompt: string }>),

  // 对话式创作（Codex 大脑）
  agentChat: (messages: { role: string; content: string }[]) =>
    fetch('/api/agent/chat', opts({ messages }))
      .then(j<{ reply: string; results: { type: string; project_id?: number; job_id?: number; title?: string; n_episodes?: number; skipped?: string }[] }>),
  agentHistory: () =>
    fetch('/api/agent/history', opts())
      .then(j<{ role: string; content: string; results?: { type: string; project_id?: number; job_id?: number; title?: string; n_episodes?: number; skipped?: string }[] }[]>),
  agentClearHistory: () => fetch('/api/agent/history', opts(undefined, 'DELETE')).then(j<{ ok: boolean }>),

  // GPU 算力监控
  monitorWorkers: () => fetch('/api/monitor/workers', opts()).then(j<WorkerSnap>),

  // 角色定妆照上传/更换
  uploadCharacterPhoto: (cid: number, file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return fetch(`/api/characters/${cid}/photo`, { method: 'POST', credentials: 'include', body: fd })
      .then(j<{ ok: boolean; ref_asset_id: number; photo_url: string | null }>)
  },

  // —— 用户管理（管理员）——
  users: () => fetch('/api/users', opts()).then(j<AdminUser[]>),
  createUser: (b: { username: string; password: string; role: string }) => fetch('/api/users', opts(b)).then(j<{ ok: boolean }>),
  disableUser: (id: number) => fetch(`/api/users/${id}/disable`, opts({}, 'POST')).then(j<{ ok: boolean }>),

  // 图片上传（multipart：不能走 JSON opts，浏览器自动带 boundary）
  uploadAsset: (file: File, type: string = 'reference') => {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('type', type)
    return fetch('/api/assets', { method: 'POST', credentials: 'include', body: fd }).then(j<AssetUploadResult>)
  },

  // —— 改编模式：多图 + 角色标注 + 想法 ——
  createAdaptation: (chars: AdaptChar[], meta: AdaptMeta) => {
    const fd = new FormData()
    chars.forEach(c => {
      fd.append('files', c.file)
      fd.append('names', c.name)
      fd.append('genders', c.gender)
      fd.append('descs', c.desc ?? '')
    })
    Object.entries(meta).forEach(([k, v]) => fd.append(k, String(v)))
    return fetch('/api/adaptation', { method: 'POST', credentials: 'include', body: fd }).then(j<{ id: number; status: string }>)
  },
}
