import { Routes, Route } from 'react-router-dom'
import { AuthProvider } from './auth/AuthContext'
import { RequireAuth } from './auth/RequireAuth'
import { AppShell } from './components/AppShell'
import Login from './pages/Login'
import Landing from './pages/Landing'
import ProStudio from './pages/ProStudio'
import TemplateStudio from './pages/TemplateStudio'
import AdaptCreate from './pages/AdaptCreate'
import ChatCreate from './pages/ChatCreate'
import Library from './pages/Library'
import ProjectDetail from './pages/ProjectDetail'
import Characters from './pages/Characters'
import Voices from './pages/Voices'
import Users from './pages/Users'
import GpuMonitor from './pages/GpuMonitor'

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route element={<RequireAuth><AppShell /></RequireAuth>}>
          <Route path="/" element={<Landing />} />
          <Route path="/create/pro" element={<ProStudio />} />
          <Route path="/create/template" element={<TemplateStudio />} />
          <Route path="/create/adapt" element={<AdaptCreate />} />
          <Route path="/create/chat" element={<ChatCreate />} />
          <Route path="/projects" element={<Library />} />
          <Route path="/projects/:id" element={<ProjectDetail />} />
          <Route path="/characters" element={<Characters />} />
          <Route path="/voices" element={<Voices />} />
          <Route path="/gpu" element={<GpuMonitor />} />
          <Route path="/users" element={<Users />} />
        </Route>
      </Routes>
    </AuthProvider>
  )
}
