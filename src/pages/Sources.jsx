import { useEffect, useState } from 'react'
import { ShieldCheck, ArrowLeft, BadgeCheck } from 'lucide-react'
import { Card, SectionHeader, Badge, Button, Skeleton } from '../components/ui'

const sources = [
  { id: 'pib', name: 'PIB Fact Check', category: 'Government', reliability: 96, verifications: 1240, checked: '12 min ago', tone: 'var(--green)',
    history: [['Verified: ₹50,000 scheme claim', '2h ago'], ['Verified: election dates', '1d ago'], ['Corrected: quota notice', '3d ago']],
    articles: ['Fact Check: No such ₹50,000 scheme announced', 'Advisory on fake prize-scheme forwards'],
    categories: ['Politics', 'Government schemes', 'Viral claims'] },
  { id: 'altnews', name: 'Alt News', category: 'Independent', reliability: 93, verifications: 980, checked: '26 min ago', tone: 'var(--green)',
    history: [['Debunked: old wildfire clip', '4h ago'], ['Reviewed: vaccination story', '2d ago']],
    articles: ['Clip claiming a cash giveaway is from 2019'],
    categories: ['Media', 'Health', 'Viral media'] },
  { id: 'who', name: 'WHO Bulletin', category: 'International', reliability: 91, verifications: 860, checked: '1h ago', tone: 'var(--green)',
    history: [['Confirmed: vaccination guidance', '5h ago'], ['Updated: travel advisory', '2d ago']],
    articles: ['Immunization update for adults, 2026'],
    categories: ['Health', 'Policy'] },
  { id: 'hindu', name: 'The Hindu', category: 'Newspaper', reliability: 88, verifications: 740, checked: '2h ago', tone: 'var(--amber)',
    history: [['Corrected: rate figure', '6h ago'], ['Verified: RBI policy text', '1d ago']],
    articles: ['RBI holds repo rate steady at 6.5%'],
    categories: ['Finance', 'Policy', 'National'] },
  { id: 'demoblog', name: 'HealthWire Blog', category: 'Blog', reliability: 41, verifications: 23, checked: '1d ago', tone: 'var(--red)',
    history: [['Flagged: unverified claim', '1d ago']],
    articles: ['Study claims screen time rewires brains'],
    categories: ['Health', 'Science'] },
]

export default function Sources() {
  const [selected, setSelected] = useState(null)
  const [ready, setReady] = useState(false)
  useEffect(() => { const t = setTimeout(() => setReady(true), 500); return () => clearTimeout(t) }, [])
  const source = sources.find((s) => s.id === selected)

  if (source) {
    return (
      <div className="page">
        <SectionHeader
          eyebrow="Source details"
          title={source.name}
          description={`${source.category} · ${source.verifications.toLocaleString()} verifications · Last checked ${source.checked}`}
          action={<Button variant="secondary" size="sm" onClick={() => setSelected(null)}><ArrowLeft size={14} /> Back</Button>}
        />
        <div className="grid">
          <Card className="span-8" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <h3 className="text-h3">Verification history</h3>
            {source.history.map(([text, time]) => (
              <div key={text} style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '1px solid var(--border-subtle)', paddingBottom: 10 }}>
                <span className="text-caption" style={{ color: 'var(--text-primary)' }}>{text}</span>
                <span className="text-caption">{time}</span>
              </div>
            ))}
            <h3 className="text-h3" style={{ marginTop: 8 }}>Recent articles</h3>
            {source.articles.map((a) => (
              <p key={a} className="text-caption" style={{ color: 'var(--text-primary)' }}>{a}</p>
            ))}
          </Card>
          <div className="span-4" style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
            <Card style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <span className="text-meta">Reliability score</span>
                <Badge variant="neutral">Demo data</Badge>
              </div>
              <p className="text-h1" style={{ color: source.tone }}>{source.reliability}%</p>
            </Card>
            <Card style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <h3 className="text-h3">Categories</h3>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                {source.categories.map((c) => <Badge key={c} variant="neutral">{c}</Badge>)}
              </div>
            </Card>
            <Card>
              <h3 className="text-h3">Methodology</h3>
              <p className="text-caption" style={{ marginTop: 8 }}>Reliability scores are demo values until a documented scoring methodology is implemented.</p>
            </Card>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="page">
      <SectionHeader eyebrow="Verification" title="Trusted Sources" description="Publishers and fact-checking outlets used during verification." />
      {!ready ? (
        <div className="grid">{[0, 1, 2, 3, 4].map((i) => <div key={i} className="span-4"><Skeleton height={140} radius={12} /></div>)}</div>
      ) : (
      <div className="grid">
        {sources.map((s) => (
          <button key={s.id} className="card span-4 source-card-btn" onClick={() => setSelected(s.id)} style={{ textAlign: 'left', cursor: 'pointer', transition: 'border-color 160ms ease' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <span className="source-logo"><ShieldCheck size={18} /></span>
              <div>
                <p style={{ fontWeight: 600, fontSize: 15 }}>{s.name}</p>
                <span className="text-meta" style={{ textTransform: 'none', letterSpacing: 0 }}>{s.category}</span>
              </div>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 16 }}>
              <span>
                <span className="text-meta" style={{ display: 'block' }}>Reliability · demo</span>
                <strong style={{ color: s.tone }}>{s.reliability}%</strong>
              </span>
              <span style={{ textAlign: 'right' }}>
                <span className="text-meta" style={{ display: 'block' }}>Verifications</span>
                <strong>{s.verifications.toLocaleString()}</strong>
              </span>
            </div>
            <p className="text-caption" style={{ marginTop: 12 }}>Last checked {s.checked}</p>
          </button>
        ))}
      </div>
      )}
      <p className="text-caption" style={{ color: 'var(--text-muted)' }}><BadgeCheck size={12} style={{ display: 'inline', verticalAlign: '-2px' }} /> Reliability figures are placeholder demo data.</p>
    </div>
  )
}
