import { Badge } from './ui'

const cards = [
  { title: 'Election results confirmed by officials', source: 'Reuters', verdict: 'verified', pos: 'card-a' },
  { title: 'Viral clip misrepresents wildfire footage', source: 'AP Fact Check', verdict: 'fake', pos: 'card-b' },
  { title: 'Study on mask guidance under review', source: 'WHO Bulletin', verdict: 'uncertain', pos: 'card-c' },
  { title: 'Market rally follows verified earnings', source: 'Bloomberg', verdict: 'verified', pos: 'card-d' },
]

const verdictVariant = { verified: 'verified', fake: 'fake', uncertain: 'uncertain' }

export default function NewsGlobe() {
  return (
    <div className="globe-stage" aria-hidden="true">
      <svg className="globe" viewBox="0 0 400 400" width="100%">
        <defs>
          <radialGradient id="globeFill" cx="38%" cy="34%" r="75%">
            <stop offset="0%" stopColor="#FFFFFF" />
            <stop offset="100%" stopColor="#F2EDE3" />
          </radialGradient>
        </defs>
        <circle cx="200" cy="200" r="130" fill="url(#globeFill)" stroke="rgba(167,134,99,0.35)" />
        <g fill="#A78663">
          <circle cx="150" cy="160" r="4"><animate attributeName="opacity" values="1;0.35;1" dur="5s" repeatCount="indefinite" /></circle>
          <circle cx="255" cy="140" r="3.5"><animate attributeName="opacity" values="0.4;1;0.4" dur="6s" repeatCount="indefinite" /></circle>
          <circle cx="270" cy="235" r="4"><animate attributeName="opacity" values="1;0.3;1" dur="7s" repeatCount="indefinite" /></circle>
          <circle cx="140" cy="245" r="3"><animate attributeName="opacity" values="0.5;1;0.5" dur="5.5s" repeatCount="indefinite" /></circle>
          <circle cx="205" cy="105" r="3.5"><animate attributeName="opacity" values="1;0.4;1" dur="6.5s" repeatCount="indefinite" /></circle>
        </g>
        <g className="globe__meridians" stroke="rgba(167,134,99,0.22)" fill="none">
          <ellipse cx="200" cy="200" rx="130" ry="52" />
          <ellipse cx="200" cy="200" rx="130" ry="100" />
          <ellipse cx="200" cy="200" rx="52" ry="130" />
          <ellipse cx="200" cy="200" rx="100" ry="130" />
          <line x1="70" y1="200" x2="330" y2="200" />
          <line x1="200" y1="70" x2="200" y2="330" />
        </g>
        <g className="globe__orbit globe__orbit--1" fill="none" stroke="rgba(167,134,99,0.40)" strokeDasharray="4 8">
          <ellipse cx="200" cy="200" rx="168" ry="60" transform="rotate(-18 200 200)" />
        </g>
        <g className="globe__orbit globe__orbit--2" fill="none" stroke="rgba(74,52,40,0.20)" strokeDasharray="3 10">
          <ellipse cx="200" cy="200" rx="180" ry="74" transform="rotate(24 200 200)" />
        </g>
        <circle cx="200" cy="200" r="3" fill="#4A3428" opacity="0.9" />
      </svg>

      {cards.map((c) => (
        <div key={c.title} className={`news-card ${c.pos}`}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
            <span className="text-meta">{c.source}</span>
            <Badge variant={verdictVariant[c.verdict]}>{c.verdict}</Badge>
          </div>
          <p style={{ fontSize: 13, fontWeight: 600, lineHeight: 1.45, color: 'var(--text-primary)' }}>{c.title}</p>
        </div>
      ))}
    </div>
  )
}
