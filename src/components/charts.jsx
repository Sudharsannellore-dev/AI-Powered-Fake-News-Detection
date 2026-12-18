export function LineChart({ data, color = 'var(--accent)', height = 160 }) {
  const w = 560, h = height, pad = 24
  const max = Math.max(...data.map((d) => d.value))
  const min = 0
  const pts = data.map((d, i) => [
    pad + (i * (w - pad * 2)) / (data.length - 1),
    h - pad - ((d.value - min) / (max - min || 1)) * (h - pad * 2),
  ])
  const path = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${p[0]},${p[1]}`).join(' ')
  const area = `${path} L${pts[pts.length - 1][0]},${h - pad} L${pts[0][0]},${h - pad} Z`
  return (
    <svg viewBox={`0 0 ${w} ${h}`} style={{ width: '100%', height: 'auto' }} role="img" aria-label="Trend line chart">
      {[0.25, 0.5, 0.75].map((t) => (
        <line key={t} x1={pad} x2={w - pad} y1={h - pad - t * (h - pad * 2)} y2={h - pad - t * (h - pad * 2)} stroke="var(--border-subtle)" />
      ))}
      <path d={area} fill={color} opacity="0.08" />
      <path d={path} fill="none" stroke={color} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      {pts.map((p, i) => <circle key={i} cx={p[0]} cy={p[1]} r="3" fill="var(--bg-surface)" stroke={color} strokeWidth="2" />)}
      {data.map((d, i) => (
        <text key={i} x={pts[i][0]} y={h - 8} textAnchor="middle" fontSize="10" fill="var(--text-muted)">{d.label}</text>
      ))}
    </svg>
  )
}

export function AreaChart({ series, labels, colors, height = 160 }) {
  const w = 560, h = height, pad = 24
  const max = Math.max(...series.flatMap((s) => s.values))
  const stepX = (w - pad * 2) / (labels.length - 1)
  return (
    <svg viewBox={`0 0 ${w} ${h}`} style={{ width: '100%', height: 'auto' }} role="img" aria-label="Distribution area chart">
      {[0.25, 0.5, 0.75].map((t) => (
        <line key={t} x1={pad} x2={w - pad} y1={h - pad - t * (h - pad * 2)} y2={h - pad - t * (h - pad * 2)} stroke="var(--border-subtle)" />
      ))}
      {series.map((s, si) => {
        const pts = s.values.map((v, i) => [pad + i * stepX, h - pad - (v / (max || 1)) * (h - pad * 2)])
        const line = pts.map((p, i) => `${i === 0 ? 'M' : 'L'}${p[0]},${p[1]}`).join(' ')
        const area = `${line} L${pts[pts.length - 1][0]},${h - pad} L${pts[0][0]},${h - pad} Z`
        return (
          <g key={s.name}>
            <path d={area} fill={colors[si]} opacity="0.08" />
            <path d={line} fill="none" stroke={colors[si]} strokeWidth="2" strokeLinejoin="round" />
          </g>
        )
      })}
      {labels.map((l, i) => (
        <text key={l} x={pad + i * stepX} y={h - 8} textAnchor="middle" fontSize="10" fill="var(--text-muted)">{l}</text>
      ))}
    </svg>
  )
}

export function Donut({ segments, centerLabel, centerValue }) {
  const r = 52, c = 2 * Math.PI * r
  const total = segments.reduce((a, s) => a + s.value, 0)
  const offsets = segments.map((_, i) => segments.slice(0, i).reduce((a, s) => a + (s.value / total) * c, 0))
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 24, flexWrap: 'wrap' }}>
      <svg width="140" height="140" viewBox="0 0 140 140" role="img" aria-label="Distribution donut chart">
        <circle cx="70" cy="70" r={r} fill="none" stroke="var(--bg-elevated)" strokeWidth="14" />
        {segments.map((s, i) => {
          const len = (s.value / total) * c
          return (
            <circle key={s.label} cx="70" cy="70" r={r} fill="none" stroke={s.color} strokeWidth="14"
              strokeDasharray={`${len} ${c - len}`} strokeDashoffset={-offsets[i]} transform="rotate(-90 70 70)" />
          )
        })}
        <text x="70" y="66" textAnchor="middle" fill="var(--text-primary)" fontSize="18" fontWeight="700">{centerValue}</text>
        <text x="70" y="84" textAnchor="middle" fill="var(--text-muted)" fontSize="10">{centerLabel}</text>
      </svg>
      <ul style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        {segments.map((s) => (
          <li key={s.label} style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 'var(--fs-caption)', color: 'var(--text-secondary)' }}>
            <span style={{ width: 8, height: 8, borderRadius: 2, background: s.color }} />
            {s.label} · <strong style={{ color: 'var(--text-primary)' }}>{s.value}%</strong>
          </li>
        ))}
      </ul>
    </div>
  )
}

export function HBars({ data, color = 'var(--accent)' }) {
  const max = Math.max(...data.map((d) => d.value))
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      {data.map((d) => (
        <div key={d.label}>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
            <span className="text-caption" style={{ color: 'var(--text-primary)' }}>{d.label}</span>
            <span className="text-caption">{d.value}</span>
          </div>
          <div className="progress"><div className="progress__bar" style={{ width: `${(d.value / max) * 100}%`, background: d.color ?? color }} /></div>
        </div>
      ))}
    </div>
  )
}
