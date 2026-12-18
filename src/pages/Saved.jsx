import { useState } from 'react'
import { LayoutGrid, List, X, ExternalLink, Inbox } from 'lucide-react'
import { Card, Badge, Button, IconButton, EmptyState, SectionHeader } from '../components/ui'
import { historyData, formatTime, predictionMeta } from '../data/mock'

export default function Saved() {
  const [view, setView] = useState('grid')
  const [items, setItems] = useState(() => historyData.filter((h) => h.saved))

  const remove = (id) => setItems((prev) => prev.filter((i) => i.id !== id))

  return (
    <div className="page">
      <SectionHeader
        eyebrow="Library"
        title="Saved Articles"
        description="Bookmark articles and reports to revisit them later."
        action={
          <div style={{ display: 'flex', gap: 8 }}>
            <IconButton bordered tip="Grid view" onClick={() => setView('grid')} style={view === 'grid' ? { color: 'var(--accent-hover)', borderColor: 'var(--accent-border)' } : undefined}><LayoutGrid size={16} /></IconButton>
            <IconButton bordered tip="List view" onClick={() => setView('list')} style={view === 'list' ? { color: 'var(--accent-hover)', borderColor: 'var(--accent-border)' } : undefined}><List size={16} /></IconButton>
          </div>
        }
      />

      {items.length === 0 ? (
        <Card>
          <EmptyState icon={<Inbox size={20} />} title="Nothing saved yet" description="Save articles from your analysis results to revisit them later." />
        </Card>
      ) : (
        <div className={view === 'grid' ? 'grid' : 'saved-list'}>
          {items.map((it) => {
            const meta = predictionMeta[it.prediction]
            return (
              <Card key={it.id} className={`saved-card ${view === 'list' ? 'saved-card--list' : 'span-4'} fade-in`}>
                <span className="saved-thumb">{it.domain.slice(0, 2).toUpperCase()}</span>
                <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: 6 }}>
                  <span className="text-meta" style={{ textTransform: 'none', letterSpacing: 0 }}>{it.domain} · Saved {formatTime(it.date)}</span>
                  <p style={{ fontWeight: 600, fontSize: 14, lineHeight: 1.45 }}>{it.title}</p>
                  <div style={{ marginTop: 4 }}><Badge variant={meta.variant}>{meta.label}</Badge></div>
                </div>
                <div style={{ display: 'flex', gap: 8 }}>
                  <Button variant="secondary" size="sm">Open <ExternalLink size={13} /></Button>
                  <IconButton tip="Remove" onClick={() => remove(it.id)}><X size={15} /></IconButton>
                </div>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
