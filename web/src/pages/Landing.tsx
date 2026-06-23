import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, Project } from '../api/client'
import { ProjectCard } from '../components/ProjectCard'
import { ModeCard } from '../components/ModeCard'
import { NavTile } from '../components/NavTile'
import { IconSliders, IconFilm, IconWand, IconLibrary, IconUsers, IconMic } from '../components/icons'

export default function Landing() {
  const [recent, setRecent] = useState<Project[]>([])
  useEffect(() => { api.projects().then(ps => setRecent(ps.slice(0, 6))).catch(() => {}) }, [])

  return (
    <div>
      {/* Hero */}
      <div className="bg-radial-brand border-b border-line">
        <div className="max-w-6xl mx-auto px-6 pt-16 pb-12 text-center">
          <h1 className="text-4xl sm:text-5xl font-semibold tracking-tight text-ink">AI 视频生成平台</h1>
          <p className="text-sub mt-4 text-base sm:text-lg">从一句话、一张图，到整部短剧 —— 三种创作方式，一站搞定。</p>
        </div>
      </div>

      <div className="max-w-6xl mx-auto px-6 py-10">
        {/* 三模式 */}
        <div className="grid md:grid-cols-3 gap-4">
          <ModeCard to="/create/pro" accent="brand" icon={<IconSliders className="w-6 h-6" />}
            title="专业模式" subtitle="深度自定义 · 适合高级创作者。逐条文生/图生视频，全参数与预设可调。" />
          <ModeCard to="/create/template" accent="gold" icon={<IconFilm className="w-6 h-6" />}
            title="模板模式" subtitle="一键生成 · 适合批量出片。输入一句想法，AI 自动写剧本、分镜、配音、成片。" />
          <ModeCard to="/create/adapt" accent="info" icon={<IconWand className="w-6 h-6" />}
            title="改编模式" subtitle="上传素材 · 自动二创。上传角色/参考图，AI 用这些形象生成全新剧集。" />
        </div>

        {/* 最近作品 */}
        {recent.length > 0 && (
          <section className="mt-12">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-medium">最近作品</h2>
              <Link to="/projects" className="text-sm text-sub hover:text-ink">查看全部 →</Link>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
              {recent.map(p => <ProjectCard key={p.id} p={p} />)}
            </div>
          </section>
        )}

        {/* 库入口 */}
        <section className="mt-12">
          <h2 className="text-lg font-medium mb-4">资源库</h2>
          <div className="grid sm:grid-cols-3 gap-3">
            <NavTile to="/projects" icon={<IconLibrary className="w-5 h-5" />} title="剧集库" desc="全部生成的剧集与作品" />
            <NavTile to="/characters" icon={<IconUsers className="w-5 h-5" />} title="角色库" desc="固定角色形象与专属嗓音" />
            <NavTile to="/voices" icon={<IconMic className="w-5 h-5" />} title="配音库" desc="174 个真实克隆音色，可试听" />
          </div>
        </section>
      </div>
    </div>
  )
}
