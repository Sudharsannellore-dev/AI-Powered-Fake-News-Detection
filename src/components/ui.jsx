import { useEffect, useRef, useState } from 'react'

export function Button({ variant = 'primary', size = 'md', children, ...props }) {
  return <button className={`btn btn--${variant} btn--${size}`} {...props}>{children}</button>
}

export function IconButton({ children, bordered = false, tip, className = '', ...props }) {
  return (
    <button className={`icon-btn ${bordered ? 'icon-btn--bordered' : ''} ${tip ? 'tooltip' : ''} ${className}`} data-tip={tip} aria-label={tip} {...props}>
      {children}
    </button>
  )
}

export function Card({ variant = '', className = '', children, ...props }) {
  return <div className={`card ${variant ? `card--${variant}` : ''} ${className}`} {...props}>{children}</div>
}

export function Badge({ variant = 'neutral', children }) {
  return <span className={`badge badge--${variant}`}>{children}</span>
}

export function Input({ icon, label, ...props }) {
  const inner = icon ? (
    <div className="input-wrap">
      {icon}
      <input className="input" {...props} />
    </div>
  ) : (
    <input className="input" {...props} />
  )
  return label ? <div className="field"><label className="field__label">{label}</label>{inner}</div> : inner
}

export function Textarea({ label, ...props }) {
  const inner = <textarea className="textarea" {...props} />
  return label ? <div className="field"><label className="field__label">{label}</label>{inner}</div> : inner
}

export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => (
        <button
          key={t.id}
          role="tab"
          aria-selected={value === t.id}
          className={`tabs__item ${value === t.id ? 'tabs__item--active' : ''}`}
          onClick={() => onChange(t.id)}
        >
          {t.label}
        </button>
      ))}
    </div>
  )
}

export function ProgressBar({ value, variant = '' }) {
  const pct = Math.min(100, Math.max(0, value))
  return (
    <div className="progress">
      <div className={`progress__bar ${variant ? `progress__bar--${variant}` : ''}`} style={{ width: `${pct}%` }} />
    </div>
  )
}

export function Dropdown({ trigger, items, align = 'right' }) {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)
  useEffect(() => {
    const onClick = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false) }
    const onKey = (e) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', onClick)
    document.addEventListener('keydown', onKey)
    return () => { document.removeEventListener('mousedown', onClick); document.removeEventListener('keydown', onKey) }
  }, [])
  return (
    <div className="dropdown" ref={ref}>
      <span
        role="button"
        tabIndex={0}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setOpen((v) => !v) } }}
        style={{ display: 'inline-flex' }}
      >{trigger}</span>
      {open && (
        <div className="dropdown__menu" style={align === 'left' ? { left: 0, right: 'auto' } : undefined}>
          {items.map((item, i) =>
            item.divider ? <div key={i} className="dropdown__divider" /> : (
              <button key={i} type="button" className={`dropdown__item ${item.active ? 'dropdown__item--active' : ''}`} onClick={() => { item.onClick?.(); setOpen(false) }}>
                {item.icon}{item.label}
              </button>
            )
          )}
        </div>
      )}
    </div>
  )
}

export function Avatar({ initials = 'TS', size = 'md' }) {
  return <span className={`avatar avatar--${size}`}>{initials}</span>
}

export function Tooltip({ tip, children }) {
  return <span className="tooltip" data-tip={tip} style={{ display: 'inline-flex' }}>{children}</span>
}

export function SectionHeader({ eyebrow, title, description, action }) {
  return (
    <div className="section-header">
      <div className="section-header__text">
        {eyebrow && <span className="text-meta">{eyebrow}</span>}
        <h2 className="text-h2">{title}</h2>
        {description && <p className="text-caption">{description}</p>}
      </div>
      {action}
    </div>
  )
}

export function EmptyState({ icon, title, description, action }) {
  return (
    <div className="empty">
      {icon && <div className="empty__icon">{icon}</div>}
      <h3 className="text-h3">{title}</h3>
      {description && <p className="text-caption" style={{ maxWidth: 360 }}>{description}</p>}
      {action && <div style={{ marginTop: 8 }}>{action}</div>}
    </div>
  )
}

export function LoadingState({ label = 'Loading…' }) {
  return <div className="loading" role="status"><span className="spinner" />{label}</div>
}

export function Skeleton({ width = '100%', height = 16, radius }) {
  return <span className="skeleton" style={{ width, height, borderRadius: radius }} aria-hidden="true" />
}

export function ErrorState({ icon, title = 'Something went wrong', description = 'We couldn\'t complete the analysis. Please try again.', action }) {
  return (
    <div className="error" role="alert">
      {icon && <div className="error__icon">{icon}</div>}
      <h3 className="text-h3">{title}</h3>
      <p className="text-caption" style={{ maxWidth: 380 }}>{description}</p>
      {action && <div style={{ marginTop: 8 }}>{action}</div>}
    </div>
  )
}
