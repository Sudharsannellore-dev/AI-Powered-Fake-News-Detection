import { useEffect, useState } from 'react'
import { ArrowUpRight, ArrowDownRight } from 'lucide-react'
import { Card, SectionHeader, Skeleton } from '../components/ui'
import { LineChart, AreaChart, Donut, HBars } from '../components/charts'

const volume = [
  { label: 'Mon', value: 420 }, { label: 'Tue', value: 510 }, { label: 'Wed', value: 468 },
  { label: 'Thu', value: 640 }, { label: 'Fri', value: 720 }, { label: 'Sat', value: 530 }, { label: 'Sun', value: 610 },
]

const split = {
  labels: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'],
  series: [
    { name: 'Fake', values: [120, 140, 110, 180, 210, 150, 170] },
    { name: 'Real', values: [260, 310, 290, 380, 430, 320, 360] },
    { name: 'Uncertain', values: [40, 60, 68, 80, 80, 60, 80] },
  ],
}

const categories = [
  { label: 'Politics', value: 214 }, { label: 'Health', value: 176 }, { label: 'Finance', value: 132 },
  { label: 'Science', value: 96 }, { label: 'Entertainment', value: 74 },
]

const languages = [
  { label: 'English', value: 58 }, { label: 'Hindi', value: 21 }, { label: 'Spanish', value: 9 },
  { label: 'French', value: 7 }, { label: 'Other', value: 5 },
]

const reliability = [
  { label: 'High (90–100)', value: 12, color: 'var(--green)' },
  { label: 'Medium (70–89)', value: 21, color: 'var(--amber)' },
  { label: 'Low (<70)', value: 8, color: 'var(--red)' },
]

const topics = [
  { rank: 1, topic: '₹50,000 citizen scheme claim', volume: 1284, delta: '+38%' },
  { rank: 2, topic: 'Fabricated wildfire footage', volume: 932, delta: '+21%' },
  { rank: 3, topic: 'Fake vaccination story', volume: 761, delta: '-9%', down: true },
  { rank: 4, topic: 'Edited market crash clip', volume: 540, delta: '+12%' },
]

const kpis = [
  { label: 'Articles Analyzed', value: '3.9K', trend: '+12%', up: true },
  { label: 'Fake News Detected', value: '1,050', trend: '+8%', up: true, tone: 'var(--red)' },
  { label: 'Real News', value: '2,370', trend: '+15%', up: true, tone: 'var(--green)' },
  { label: 'Uncertain', value: '480', trend: '-4%', up: false, tone: 'var(--amber)' },
  { label: 'Average Confidence', value: '87.4%', trend: '+2.1%', up: true },
]

export default function Trends() {
  const [ready, setReady] = useState(false)
  useEffect(() => { const t = setTimeout(() => setReady(true), 500); return () => clearTimeout(t) }, [])

  return (
    <div className="page">
      <SectionHeader eyebrow="Network" title="News & Misinformation Trends" description="Understand how misinformation patterns are changing." />

      {!ready ? (
        <>
          <div className="kpi-grid">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} height={96} radius={12} />)}</div>
          <Card><Skeleton height={200} /></Card>
          <Card><Skeleton height={200} /></Card>
        </>
      ) : (
        <>

      <div className="kpi-grid">
        {kpis.map((k) => (
          <Card key={k.label} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <span className="text-meta" style={{ letterSpacing: '0.04em', textTransform: 'none' }}>{k.label}</span>
            <p className="text-h2" style={{ color: k.tone }}>{k.value}</p>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 'var(--fs-caption)', color: k.up ? 'var(--green)' : 'var(--red)' }}>
              {k.up ? <ArrowUpRight size={13} /> : <ArrowDownRight size={13} />} {k.trend} vs last week
            </span>
          </Card>
        ))}
      </div>

      <div className="grid">
        <Card className="span-8" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <h3 className="text-h3">Detection volume</h3>
          <LineChart data={volume} />
        </Card>
        <Card className="span-4" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <h3 className="text-h3">Fake vs real distribution</h3>
          <Donut
            segments={[
              { label: 'Fake', value: 27, color: 'var(--red)' },
              { label: 'Real', value: 61, color: 'var(--green)' },
              { label: 'Uncertain', value: 12, color: 'var(--amber)' },
            ]}
            centerValue="3.9K"
            centerLabel="ANALYZED"
          />
        </Card>

        <Card className="span-8" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <h3 className="text-h3">Fake vs real over time</h3>
          <AreaChart
            labels={split.labels}
            series={split.series}
            colors={['var(--red)', 'var(--green)', 'var(--amber)']}
          />
        </Card>
        <Card className="span-4" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <h3 className="text-h3">Most common categories</h3>
          <HBars data={categories} />
        </Card>

        <Card className="span-8" style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          <h3 className="text-h3" style={{ marginBottom: 8 }}>Trending topics</h3>
          {topics.map((t) => (
            <div className="trend-item" key={t.topic}>
              <span className="text-meta" style={{ width: 20 }}>{t.rank}</span>
              <span style={{ flex: 1, fontWeight: 600, fontSize: 14 }}>{t.topic}</span>
              <span className="text-caption">{t.volume.toLocaleString()} reports</span>
              <span className="text-caption" style={{ color: t.down ? 'var(--red)' : 'var(--green)' }}>{t.delta}</span>
            </div>
          ))}
        </Card>
        <div className="span-4" style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
          <Card style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <h3 className="text-h3">Language distribution</h3>
            <HBars data={languages} color="var(--accent)" />
          </Card>
          <Card style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <h3 className="text-h3">Source reliability</h3>
            <HBars data={reliability} />
          </Card>
        </div>
        </div>
        </>
      )}
    </div>
  )
}
