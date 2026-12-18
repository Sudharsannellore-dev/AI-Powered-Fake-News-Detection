import { NavLink } from 'react-router-dom'
import { Home, ScanSearch, History, Bookmark, TrendingUp, ShieldCheck, Settings, Radio } from 'lucide-react'
import { Avatar } from './ui'

const items = [
  { to: '/', label: 'Home', icon: Home },
  { to: '/analyze', label: 'Analyze', icon: ScanSearch },
  { to: '/news', label: 'Live News', icon: Radio },
  { to: '/history', label: 'History', icon: History },
  { to: '/saved', label: 'Saved Articles', icon: Bookmark },
  { to: '/trends', label: 'Trends', icon: TrendingUp },
  { to: '/sources', label: 'Sources', icon: ShieldCheck },
  { to: '/settings', label: 'Settings', icon: Settings },
]

export default function Sidebar() {
  return (
    <aside className="sidebar">
      <div className="sidebar__logo">
        <img className="sidebar__logo-img" src="/truthscan-logo.png" alt="TruthScan" />
        <span className="sidebar__logo-text">TruthScan</span>
      </div>
      <nav className="sidebar__nav" aria-label="Primary">
        {items.map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => `nav-item ${isActive ? 'nav-item--active' : ''}`} title={label}>
            <Icon size={18} />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>
      <div className="sidebar__footer">
        <div className="promo-card">
          <span className="text-meta">TruthScan</span>
          <p style={{ fontSize: 'var(--fs-caption)', color: 'var(--text-secondary)', lineHeight: 1.5 }}>
            Truth in every story. Verify before you share.
          </p>
          <a href="#" onClick={(e) => e.preventDefault()}>How verification works →</a>
        </div>
        <div className="user-chip">
          <Avatar initials="AM" size="sm" />
          <div className="user-chip__info">
            <span className="user-chip__name">Alex Morgan</span>
            <span className="user-chip__plan">Pro plan</span>
          </div>
        </div>
      </div>
    </aside>
  )
}
