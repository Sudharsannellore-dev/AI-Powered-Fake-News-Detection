import { useEffect, useMemo, useState } from 'react'
import { Search, ArrowUpDown } from 'lucide-react'
import { Card, Tabs, Input, Badge, Button, Dropdown, SectionHeader, Skeleton } from '../components/ui'
import { historyData, formatTime, predictionMeta } from '../data/mock'
import { getHistory } from '../api'

const filters = [
  { id: 'all', label: 'All' },
  { id: 'real', label: 'Likely Real' },
  { id: 'fake', label: 'Likely Fake' },
  { id: 'uncertain', label: 'Uncertain' },
]

const sortOptions = [
  { id: 'newest', label: 'Newest first' },
  { id: 'oldest', label: 'Oldest first' },
  { id: 'high', label: 'Highest confidence' },
  { id: 'low', label: 'Lowest confidence' },
]

const mapPrediction = (p) => {
  if (!p) return 'uncertain'
  const v = String(p).toUpperCase()
  if (v.includes('FAKE') || v === 'FALSE' || v.includes('MOSTLY FALSE')) return 'fake'
  if (v.includes('REAL')) return 'real'
  return 'uncertain'
}

const mapApi = (item, i) => ({
  id: item.id ?? i,
  title: item.title ?? 'Untitled article',
  domain: item.source ?? '—',
  prediction: mapPrediction(item.prediction),
  confidence: Math.round((item.confidence ?? 0) * 1000) / 10,
  model: item.model,
  date: new Date(item.created_at ?? Date.now()),
})

export default function History() {
  const [tab, setTab] = useState('all')
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState('newest')
  const [rows, setRows] = useState(null)
  const [offline, setOffline] = useState(false)

  useEffect(() => {
    let cancelled = false
    getHistory()
      .then((data) => { if (!cancelled) setRows(data.map(mapApi)) })
      .catch(() => { if (!cancelled) { setRows(historyData); setOffline(true) } })
    return () => { cancelled = true }
  }, [])

  const filtered = useMemo(() => {
    if (!rows) return []
    let r = rows.filter((h) => tab === 'all' || h.prediction === tab)
    if (query) r = r.filter((h) => (h.title + h.domain).toLowerCase().includes(query.toLowerCase()))
    const sorted = [...r]
    if (sort === 'newest') sorted.sort((a, b) => b.date - a.date)
    if (sort === 'oldest') sorted.sort((a, b) => a.date - b.date)
    if (sort === 'high') sorted.sort((a, b) => b.confidence - a.confidence)
    if (sort === 'low') sorted.sort((a, b) => a.confidence - b.confidence)
    return sorted
  }, [rows, tab, query, sort])

  return (
    <div className="page">
      <SectionHeader eyebrow="Archive" title="Analysis History" description="Review articles you've analyzed previously." />

      <div className="toolbar">
        <div style={{ flex: 1, maxWidth: 320 }}>
          <Input icon={<Search size={16} />} placeholder="Search articles…" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search history" />
        </div>
        <Tabs tabs={filters} value={tab} onChange={setTab} />
        <Dropdown
          trigger={<Button variant="secondary" size="sm"><ArrowUpDown size={14} /> {sortOptions.find((s) => s.id === sort).label}</Button>}
          items={sortOptions.map((s) => ({ label: s.label, onClick: () => setSort(s.id) }))}
        />
      </div>

      {offline && <Badge variant="uncertain">Showing demo data — backend offline</Badge>}

      <Card className="htable" style={{ padding: 0 }}>
        <div className="htable__head">
          <span>Article</span>
          <span>Prediction</span>
          <span>Confidence</span>
          <span>Model</span>
          <span>Date</span>
          <span style={{ textAlign: 'right' }}>Actions</span>
        </div>
        {!rows && (
          <div style={{ padding: 24, display: 'flex', flexDirection: 'column', gap: 16 }}>
            {[0, 1, 2].map((i) => <Skeleton key={i} height={44} />)}
          </div>
        )}
        {rows && filtered.length === 0 && <p className="text-caption" style={{ padding: 24, textAlign: 'center' }}>No matching analyses.</p>}
        {filtered.map((r) => {
          const meta = predictionMeta[r.prediction]
          return (
            <div className="htable__row fade-in" key={r.id}>
              <div className="htable__article">
                <p style={{ fontWeight: 600, fontSize: 14, lineHeight: 1.4 }}>{r.title}</p>
                <span className="text-caption">{r.domain}</span>
              </div>
              <span><Badge variant={meta.variant}>{meta.label}</Badge></span>
              <span className="text-caption" style={{ color: 'var(--text-primary)', fontWeight: 600 }}>{r.confidence}%</span>
              <span className="text-caption">{r.model}</span>
              <span className="text-caption">{formatTime(r.date)}</span>
              <span style={{ textAlign: 'right' }}><Button variant="ghost" size="sm">View</Button></span>
            </div>
          )
        })}
      </Card>
    </div>
  )
}
