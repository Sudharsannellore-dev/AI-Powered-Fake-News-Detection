import { lazy, Suspense } from 'react'
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import Sidebar from './components/Sidebar'
import Navbar from './components/Navbar'
import MobileNav from './components/MobileNav'
import Home from './pages/Home'
import { LoadingState } from './components/ui'

const Analyze = lazy(() => import('./pages/Analyze'))
const News = lazy(() => import('./pages/News'))
const History = lazy(() => import('./pages/History'))
const Saved = lazy(() => import('./pages/Saved'))
const Trends = lazy(() => import('./pages/Trends'))
const Sources = lazy(() => import('./pages/Sources'))
const Settings = lazy(() => import('./pages/Settings'))

function Shell() {
  return (
    <>
      <a className="skip-link" href="#main-content">Skip to content</a>
      <div className="app-shell">
        <Sidebar />
        <div className="main">
          <Navbar />
          <main id="main-content">
            <Suspense fallback={<div className="page"><LoadingState label="Loading page…" /></div>}>
              <Routes>
                <Route path="/" element={<Home />} />
                <Route path="/analyze" element={<Analyze />} />
                <Route path="/news" element={<News />} />
                <Route path="/history" element={<History />} />
                <Route path="/saved" element={<Saved />} />
                <Route path="/trends" element={<Trends />} />
                <Route path="/sources" element={<Sources />} />
                <Route path="/settings" element={<Settings />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </Suspense>
          </main>
        </div>
        <MobileNav />
      </div>
    </>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <Shell />
    </BrowserRouter>
  )
}
