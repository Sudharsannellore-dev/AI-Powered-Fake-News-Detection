import { Search, Bell, ChevronDown, User, Settings as SettingsIcon } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { Avatar, Dropdown, IconButton, Input } from './ui'

export default function Navbar() {
  const navigate = useNavigate()
  const name = 'Guest'
  const initials = 'G'
  return (
    <header className="topbar">
      <img className="topbar__logo" src="/truthscan-logo.png" alt="TruthScan" />
      <div className="topbar__search">
        <Input icon={<Search size={16} />} placeholder="Search articles, claims, sources…" aria-label="Search" />
      </div>
      <div className="topbar__spacer" />
      <IconButton bordered tip="Notifications" aria-label="Notifications">
        <Bell size={17} />
        <span style={{ position: 'absolute', top: 9, right: 10, width: 7, height: 7, borderRadius: 999, background: 'var(--accent)' }} />
      </IconButton>
      <div className="topbar__divider" />
      <div className="topbar__user">
        <Avatar initials={initials} size="sm" />
        <div className="topbar__user-name">
          <span style={{ fontSize: 'var(--fs-caption)', fontWeight: 600 }}>{name}</span>
          <span></span>
        </div>
        <Dropdown
          trigger={<IconButton tip="Account menu" aria-label="Account menu"><ChevronDown size={16} /></IconButton>}
          items={[
            { label: 'Profile', icon: <User size={15} />, onClick: () => navigate('/settings') },
            { label: 'Settings', icon: <SettingsIcon size={15} />, onClick: () => navigate('/settings') },
          ]}
        />
      </div>
    </header>
  )
}
