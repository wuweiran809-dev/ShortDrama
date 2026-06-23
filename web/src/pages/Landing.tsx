import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, Project } from '../api/client'
import { ProjectCard } from '../components/ProjectCard'
import { IconSliders, IconFilm, IconWand, IconLibrary, IconUsers, IconMic, IconSparkles } from '../components/icons'

type Mode = 'pro' | 'template' | 'adapt'

const MODES: { key: Mode; to: string; title: string; desc: string; icon: typeof IconFilm; accent: string }[] = [
  { key: 'template', to: '/create/template', title: '模板模式', desc: '一句话 → AI 写剧本 / 分镜 / 配音 → 自动整集成片', icon: IconFilm, accent: 'from-info to-brand' },
  { key: 'pro', to: '/create/pro', title: '专业模式', desc: '逐镜精修 · 全参数可调 · 续接 / 配音 / AI 想词', icon: IconSliders, accent: 'from-brand to-info' },
  { key: 'adapt', to: '/create/adapt', title: '改编模式', desc: '上传角色图 → 用你的形象生成一部全新短剧', icon: IconWand, accent: 'from-gold to-brand' },
]

const GENRES = [
  { label: '都市爽剧 · 重生逆袭', idea: '重生归来的豪门弃女手撕渣男贱女、商战逆袭打脸全场', genre: '都市爽剧/重生逆袭' },
  { label: '古风甜宠', idea: '冷面王爷与机灵小医女的欢喜冤家情缘', genre: '古风甜宠' },
  { label: '豪门虐恋', idea: '隐婚总裁与失忆娇妻的爱恨纠葛与重逢', genre: '豪门虐恋' },
  { label: '悬疑反转', idea: '小镇连环失踪案，真凶竟是最不起眼的那个人', genre: '悬疑反转' },
  { label: '战神归来', idea: '兵王回归都市，扮猪吃老虎一路护妻打脸', genre: '都市 / 战神' },
  { label: '萌宝团宠', idea: '天才萌宝帮失忆妈妈找回失散的霸总爸爸', genre: '萌宝 / 家庭' },
]

export default function Landing() {
  const nav = useNavigate()
  const [recent, setRecent] = useState<Project[]>([])
  const [mode, setMode] = useState<Mode>('template')
  const [idea, setIdea] = useState('')
  useEffect(() => { api.projects().then(ps => setRecent(ps.slice(0, 12))).catch(() => {}) }, [])

  const reel = recent.filter(p => p.cover_url).slice(0, 8)
  const go = () => {
    if (mode === 'template') nav(`/create/template${idea.trim() ? `?idea=${encodeURIComponent(idea.trim())}` : ''}`)
    else nav(mode === 'pro' ? '/create/pro' : '/create/adapt')
  }

  return (
    <div>
      {/* ===== Hero ===== */}
      <section className="bg-cinema border-b border-line/60">
        <div className="max-w-6xl mx-auto px-6 pt-16 pb-10">
          <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full border border-brand/30 bg-brand/10 text-brand text-xs mb-5">
            <IconSparkles className="w-3.5 h-3.5" /> AI 短剧创作平台
          </div>
          <h1 className="text-4xl sm:text-6xl font-semibold tracking-tight leading-[1.05]">
            把<span className="text-grad">一句话</span>，<br className="sm:hidden" />变成一部<span className="text-grad">竖屏短剧</span>
          </h1>
          <p className="text-sub mt-4 text-base sm:text-lg max-w-2xl">
            剧本、分镜、配音、成片，全流程一站搞定。从想法到整季剧集，分钟级出片。
          </p>

          {/* 一句话创作 主入口 */}
          <div className="mt-7 glass border border-line rounded-2xl p-3 shadow-glow max-w-3xl">
            <div className="flex items-center gap-1.5 mb-2.5">
              {MODES.map(m => (
                <button key={m.key} onClick={() => setMode(m.key)}
                  className={`px-3 py-1.5 rounded-lg text-sm transition-colors ${mode === m.key ? 'bg-brand text-white' : 'text-sub hover:text-ink hover:bg-surface2'}`}>
                  {m.title}
                </button>
              ))}
            </div>
            <div className="flex flex-col sm:flex-row gap-2.5">
              <textarea rows={2} value={idea} onChange={e => setIdea(e.target.value)}
                onKeyDown={e => { if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) go() }}
                placeholder={mode === 'adapt' ? '改编模式：进入后上传角色图…' : '描述你的剧情想法，例：重生豪门弃女手撕渣男、商战逆袭打脸全场…'}
                className="flex-1 bg-surface/70 border border-line rounded-xl px-3.5 py-2.5 text-sm text-ink placeholder:text-sub focus:border-brand outline-none resize-none leading-relaxed" />
              <button onClick={go}
                className="sm:w-32 shrink-0 inline-flex items-center justify-center gap-1.5 rounded-xl bg-grad-brand text-white font-medium py-2.5 hover:opacity-90 transition-opacity">
                <IconSparkles className="w-4 h-4" /> {mode === 'pro' ? '进创作台' : mode === 'adapt' ? '去改编' : '生成整部'}
              </button>
            </div>
          </div>

          {/* 成片展示带 */}
          {reel.length >= 3 && (
            <div className="relative overflow-hidden mt-9">
              <div className="flex gap-3 marquee w-max">
                {[...reel, ...reel].map((p, i) => (
                  <Link key={i} to={`/projects/${p.id}`} className="block w-24 sm:w-28 aspect-[9/16] rounded-xl overflow-hidden border border-line shrink-0 card-lift">
                    <img src={p.cover_url!} alt={p.name} loading="lazy" className="w-full h-full object-cover" />
                  </Link>
                ))}
              </div>
            </div>
          )}
        </div>
      </section>

      <div className="max-w-6xl mx-auto px-6 py-12 space-y-14">
        {/* ===== 创作模式大卡 ===== */}
        <section>
          <h2 className="text-xl font-medium mb-5">三种创作方式</h2>
          <div className="grid md:grid-cols-3 gap-4">
            {MODES.map(m => {
              const Icon = m.icon
              return (
                <Link key={m.key} to={m.to}
                  className="group relative overflow-hidden rounded-2xl border border-line bg-surface p-5 card-lift">
                  <div className={`w-11 h-11 rounded-xl grid place-items-center text-white bg-gradient-to-br ${m.accent} mb-4`}>
                    <Icon className="w-5 h-5" />
                  </div>
                  <div className="text-lg font-medium">{m.title}</div>
                  <div className="text-sub text-sm mt-1.5 leading-relaxed">{m.desc}</div>
                  <div className="text-brand text-sm mt-4 inline-flex items-center gap-1 group-hover:gap-2 transition-all">进入 →</div>
                </Link>
              )
            })}
          </div>
        </section>

        {/* ===== 热门题材 ===== */}
        <section>
          <div className="flex items-center justify-between mb-5">
            <h2 className="text-xl font-medium">热门题材 · 点一下开拍</h2>
            <Link to="/create/template" className="text-sm text-sub hover:text-ink">全部 →</Link>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
            {GENRES.map(g => (
              <button key={g.label}
                onClick={() => nav(`/create/template?idea=${encodeURIComponent(g.idea)}&genre=${encodeURIComponent(g.genre)}`)}
                className="text-left rounded-xl border border-line bg-surface px-4 py-3.5 card-lift">
                <div className="text-sm font-medium">{g.label}</div>
                <div className="text-xs text-sub mt-1 line-clamp-1">{g.idea}</div>
              </button>
            ))}
          </div>
        </section>

        {/* ===== 最近作品 ===== */}
        {recent.length > 0 && (
          <section>
            <div className="flex items-center justify-between mb-5">
              <h2 className="text-xl font-medium">最近作品</h2>
              <Link to="/projects" className="text-sm text-sub hover:text-ink">查看全部 →</Link>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
              {recent.slice(0, 6).map(p => <ProjectCard key={p.id} p={p} />)}
            </div>
          </section>
        )}

        {/* ===== 资源库 ===== */}
        <section>
          <h2 className="text-xl font-medium mb-5">资源库</h2>
          <div className="grid sm:grid-cols-3 gap-3">
            {[
              { to: '/projects', icon: IconLibrary, title: '剧集库', desc: '全部生成的剧集与作品' },
              { to: '/characters', icon: IconUsers, title: '角色库', desc: '固定角色形象与专属嗓音' },
              { to: '/voices', icon: IconMic, title: '配音库', desc: '174 个真实克隆音色，可试听' },
            ].map(t => {
              const Icon = t.icon
              return (
                <Link key={t.to} to={t.to} className="flex items-center gap-3 rounded-xl border border-line bg-surface px-4 py-3.5 card-lift">
                  <div className="w-9 h-9 rounded-lg bg-surface2 text-brand grid place-items-center shrink-0"><Icon className="w-5 h-5" /></div>
                  <div>
                    <div className="text-sm font-medium">{t.title}</div>
                    <div className="text-xs text-sub">{t.desc}</div>
                  </div>
                </Link>
              )
            })}
          </div>
        </section>
      </div>
    </div>
  )
}
