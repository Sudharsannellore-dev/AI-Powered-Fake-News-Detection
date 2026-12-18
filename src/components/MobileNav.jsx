import { NavLink } from 'react-router-dom'
import { Home, ScanSearch, History, Bookmark, TrendingUp, ShieldCheck, Settings, Radio } from 'lucide-react'

const items = [
  { to: '/', label: 'Home', icon: Home },
  { to: '/analyze', label: 'Analyze', icon: ScanSearch },
  { to: '/news', label: 'Live News', icon: Radio },
  { to: '/history', label: 'History', icon: History },
  { to: '/saved', label: 'Saved', icon: Bookmark },
  { to: '/trends', label: 'Trends', icon: TrendingUp },
  { to: '/sources', label: 'Sources', icon: ShieldCheck },
  { to: '/settings', label: 'Settings', icon: Settings },
]

export default function MobileNav() {
  return (
    <nav className="mobile-nav" aria-label="Primary mobile">
      {items.map(({ to, label, icon: Icon }) => (
        <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => (isActive ? 'active' : '')}>
          <Icon size={18} />
          {label}
        </NavLink>
      ))}
    </nav>
  )
}
