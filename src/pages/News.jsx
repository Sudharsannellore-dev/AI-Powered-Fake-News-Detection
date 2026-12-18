import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Search, ChevronDown, Radio, ExternalLink, Layers, Users, Flame } from 'lucide-react'
import { Card, Badge, Button, Input, Dropdown, Skeleton, ErrorState } from '../components/ui'
import { getNews, quickVerify } from '../api'

const CATEGORIES = ['All', 'India', 'World', 'Politics', 'Business', 'Technology', 'Science', 'Health', 'Sports', 'Entertainment', 'Climate', 'Crime']
const REGIONS = ['Global', 'India', 'USA', 'Europe', 'Asia', 'Middle East', 'Africa']

function timeAgo(ts) {
  const s = Math.max(Date.now() / 1000 - ts, 0)
  if (s < 60) return 'Just now'
  const m = Math.floor(s / 60)
  if (m < 60) return `${m} min ago`
  const h = Math.floor(m / 60)
  if (h < 24) return `${h} hour${h > 1 ? 's' : ''} ago`
  const d = Math.floor(h / 24)
  return `${d} day${d > 1 ? 's' : ''} ago`
}

function relUpdated(agoSec) {
  if (agoSec == null) return '—'
  if (agoSec < 5) return 'Just now'
  if (agoSec < 60) return `${agoSec} seconds ago`
  const m = Math.floor(agoSec / 60)
  if (m < 60) return `${m} minute${m > 1 ? 's' : ''} ago`
  const h = Math.floor(m / 60)
  return `${h} hour${h > 1 ? 's' : ''} ago`
}

function sourceLabel(domain) {
  return (domain || 'Unknown source').replace(/^www\./, '')
}

function outletName(domain) {
  const raw = sourceLabel(domain)
  if (raw.includes('bbc.')) return 'BBC'
  if (raw.includes('theguardian')) return 'The Guardian'
  if (raw.includes('npr.org')) return 'NPR'
  if (raw.includes('aljazeera')) return 'Al Jazeera'
  return raw
}

/** One representative image for a whole story cluster. */
function clusterImage(cluster) {
  return cluster?.image_url ?? cluster?.articles?.find((a) => a.image_url)?.image_url ?? null
}

function clusterSummary(cluster) {
  const lead = cluster.articles?.[0]
  if (cluster.source_count === 1 && lead?.description) return lead.description
  if (cluster.source_count === 1) return `Reported by ${outletName(lead?.source_domain)}.`
  return `Covered by ${cluster.source_count} articles across ${cluster.independent_source_count} independent source${cluster.independent_source_count > 1 ? 's' : ''}.`
}

/**
 * Article artwork with a skeleton while loading and a clean TruthScan placeholder
 * when the picture is missing or fails. The box always reserves its space at a
 * fixed ratio, so a slow or broken image never shifts the layout.
 */
function ArticleImage({ src, alt, featured = false, sizes, variant = 'card' }) {
  const [state, setState] = useState(src ? 'loading' : 'empty')
  const [tracked, setTracked] = useState(src)
  // A new URL means a new download: reset to the skeleton without an extra render pass.
  if (src !== tracked) {
    setTracked(src)
    setState(src ? 'loading' : 'empty')
  }

  const cls = `news-figure news-figure--${variant}${featured ? ' news-figure--featured' : ''}`

  if (!src || state === 'error') {
    return (
      <div className={`${cls} news-figure--placeholder`} role="img" aria-label={src ? 'Article image unavailable' : 'No image available for this article'}>
        <div className="news-figure__mark">
          <span className="news-figure__wordmark">TruthScan</span>
          <span className="news-figure__tagline">Verified coverage</span>
        </div>
      </div>
    )
  }

  return (
    <div className={cls}>
      {state === 'loading' && <div className="news-figure__skeleton" aria-hidden="true" />}
      <img
        src={src}
        alt={alt || ''}
        loading={featured ? 'eager' : 'lazy'}
        fetchPriority={featured ? 'high' : 'auto'}
        decoding="async"
        referrerPolicy="no-referrer"
        sizes={sizes}
        onLoad={() => setState('loaded')}
        onError={() => setState('error')}
        className={`news-figure__img${state === 'loaded' ? ' is-loaded' : ''}`}
      />
      {featured && <span className="news-figure__flag">Top story</span>}
    </div>
  )
}

const VERDICT_LABEL = { REAL: 'LIKELY TRUE', 'MOSTLY REAL': 'LIKELY TRUE', 'MIXED / MISLEADING': 'MISLEADING', 'MOSTLY FALSE': 'LIKELY FALSE', FALSE: 'LIKELY FALSE', UNVERIFIED: 'UNVERIFIED', 'INSUFFICIENT EVIDENCE': 'UNVERIFIED' }

export default function News() {
  const navigate = useNavigate()
  const [category, setCategory] = useState('All')
  const [region, setRegion] = useState('Global')
  const [q, setQ] = useState('')
  const [query, setQuery] = useState('')
  const [feed, setFeed] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [updatedAt, setUpdatedAt] = useState(null)
  const [upToDate, setUpToDate] = useState(false)
  const [newStories, setNewStories] = useState(false)
  const [expanded, setExpanded] = useState(null)
  const [quick, setQuick] = useState({})
  const sig = useRef('')
  const seq = useRef(0)
  const busy = useRef(false)

  const load = async (opts) => {
    const id = ++seq.current
    busy.current = true
    setError(null)
    try {
      const data = await getNews(opts)
      if (id !== seq.current) return
      if (data.error) {
        setFeed(null)
        setError(data.error)
        return
      }
      const newSig = data.clusters.map((c) => c.story_id).join(',')
      if (sig.current === newSig && sig.current !== '') {
        setUpToDate(true)
        setNewStories(false)
      } else if (sig.current !== '') {
        setUpToDate(false)
        setNewStories(newSig.split(',').some((id) => !sig.current.includes(id)))
      } else {
        setUpToDate(false)
        setNewStories(false)
      }
      sig.current = newSig
      setFeed(data)
      setUpdatedAt(data.updated_at ? data.updated_at * 1000 : Date.now())
    } catch (e) {
      if (id !== seq.current) return
      setError(e.message)
    } finally {
      if (id === seq.current) {
        setLoading(false)
        busy.current = false
      }
    }
  }

  useEffect(() => {
    sig.current = ''
    setFeed(null)
    setLoading(true)
    load({ category, region, q: query })
  }, [category, region, query])

  useEffect(() => {
    const t = setInterval(() => {
      if (!busy.current) load({ category, region, q: query })
    }, 60000)
    return () => clearInterval(t)
  }, [category, region, query])

  const [agoSec, setAgoSec] = useState(null)
  useEffect(() => {
    const update = () => setAgoSec(updatedAt ? Math.max(Math.floor((Date.now() - updatedAt) / 1000), 0) : null)
    update()
    const t = setInterval(update, 5000)
    return () => clearInterval(t)
  }, [updatedAt])

  const clusters = feed?.clusters ?? []
  const [featured, ...rest] = clusters

  return (
    <div className="page" style={{ gap: 24 }}>
      <div className="section-header" style={{ alignItems: 'center' }}>
        <div className="section-header__text">
          <span className="text-meta">News feed</span>
          <h1 className="text-h1">LIVE NEWS</h1>
          <p className="text-caption">What's happening right now.</p>
          <p className="text-caption" style={{ color: 'var(--text-muted)' }}>Monitor emerging stories from global news coverage and verify them before you trust them.</p>
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 6 }}>
          <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8 }}>
            {!feed?.stale && <span className="pulse-dot" aria-hidden="true" />}
            <Badge variant={feed?.stale ? 'neutral' : 'uncertain'}>{feed?.stale ? 'RECENT COVERAGE' : 'LIVE'}</Badge>
          </span>
          <span className="text-caption">Last updated: {relUpdated(agoSec)}</span>
        </div>
      </div>

      <form className="news-search-row" onSubmit={(e) => { e.preventDefault(); setQuery(q) }} style={{ display: 'flex', gap: 16, flexWrap: 'wrap' }}>
        <div style={{ flex: '1 1 280px', maxWidth: 560 }}>
          <Input icon={<Search size={16} />} placeholder="Search live news..." value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search live news" style={{ height: 44 }} />
        </div>
        <Button type="submit" size="md" style={{ height: 44, minWidth: 90 }}>Search</Button>
        <div className="region-select">
          <Dropdown
            trigger={<Button variant="secondary" size="md" style={{ height: 44, minWidth: 110 }}>{region} <ChevronDown size={14} /></Button>}
            items={REGIONS.map((r) => ({ label: r, active: region === r, onClick: () => setRegion(r) }))}
          />
        </div>
      </form>

      <div className="category-strip" role="tablist" aria-label="Categories">
        {CATEGORIES.map((c) => (
          <button key={c} role="tab" aria-selected={category === c} className={`category-pill ${category === c ? 'category-pill--active' : ''}`} onClick={() => setCategory(c)}>{c}</button>
        ))}
      </div>

      {upToDate && <p className="text-caption" style={{ color: 'var(--text-muted)' }}>You're up to date.</p>}
      {newStories && <p className="text-caption" style={{ color: 'var(--accent)', fontWeight: 600 }}>↑ New stories added to the feed.</p>}
      {feed?.note && <p className="text-caption" style={{ color: feed?.stale ? 'var(--amber)' : 'var(--text-muted)' }}>{feed.note} {feed?.stale ? 'Live refresh temporarily limited.' : ''}</p>}

      {loading && (
        <div className="grid">
          <div className="span-8 news-column">
            <Card className="news-story news-story--skeleton"><Skeleton height={300} radius="var(--radius-md)" /></Card>
            {[0, 1].map((i) => <Card key={i} className="news-story news-story--skeleton"><Skeleton height={200} radius="var(--radius-md)" /></Card>)}
          </div>
          <div className="span-4"><Card><Skeleton height={280} /></Card></div>
        </div>
      )}

      {error && !loading && (
        <Card>
          <ErrorState icon={<Radio size={20} />} title="Live news is temporarily unavailable" description={error} action={<Button size="sm" onClick={() => { setLoading(true); load({ category, region, q: query }) }}>Retry</Button>} />
        </Card>
      )}

      {feed && !loading && !error && (
        <div className="grid">
          <div className="span-8 news-column">
            <section aria-labelledby="trending-misinfo-heading" className="misinfo-section">
              <h2 id="trending-misinfo-heading" className="text-h2">Trending Misinformation</h2>
              <p className="text-caption" style={{ color: 'var(--text-muted)' }}>Claims with high recent activity and suspicious signals. Trending means high activity — not that a claim is false.</p>
              {(feed.trending_misinformation ?? []).length === 0 && (
                <Card><p className="text-caption">Not enough recent data to identify trending misinformation.</p></Card>
              )}
              {(feed.trending_misinformation ?? []).map((t) => <MisinformationCard key={t.story_id} topic={t} />)}
            </section>

            {clusters.length === 0 && (
              <Card>
                <ErrorState title="No recent coverage found for this search" description="Try a different topic, category, or region." action={<Button size="sm" onClick={() => setQuery('')}>Try another topic →</Button>} />
              </Card>
            )}

            {featured && (
              <article className="news-story news-story--featured news-story-enter">
                <ArticleImage src={clusterImage(featured)} alt={featured.canonical_title} featured sizes="(max-width: 767px) 100vw, (max-width: 1279px) 62vw, 700px" />
                <div className="news-story__body">
                  <div className="news-story__meta">
                    <span className="news-story__source">{outletName(featured.articles[0]?.source_domain)}</span>
                    <span className="news-story__dot" aria-hidden="true">·</span>
                    <time dateTime={new Date(featured.last_updated * 1000).toISOString()}>{timeAgo(featured.last_updated)}</time>
                    {featured.breaking && <Badge variant="fake">BREAKING</Badge>}
                  </div>
                  <h2 className="news-story__headline news-story__headline--featured">{featured.canonical_title}</h2>
                  {clusterSummary(featured) && <p className="news-story__summary">{clusterSummary(featured)}</p>}
                  <SourceLine cluster={featured} />
                  <div className="news-story__actions">
                    <Button size="sm" onClick={() => navigate('/analyze', { state: { payload: { mode: 'text', text: featured.canonical_title } } })}>VERIFY</Button>
                    <a className="news-story__link" href={featured.articles[0]?.url} target="_blank" rel="noreferrer">
                      <Button size="sm" variant="secondary">Open source <ExternalLink size={13} /></Button>
                    </a>
                    <Button size="sm" variant="ghost" onClick={() => setExpanded(expanded === featured.story_id ? null : featured.story_id)}>
                      View coverage ({featured.source_count})
                    </Button>
                  </div>
                  {expanded === featured.story_id && (
                    <Coverage cluster={featured} onClose={() => setExpanded(null)} quick={quick} setQuick={setQuick} onFull={() => navigate('/analyze', { state: { payload: { mode: 'text', text: featured.canonical_title } } })} />
                  )}
                </div>
              </article>
            )}

            {rest.map((c) => (
              <article key={c.story_id} className="news-story news-story-enter">
                <ArticleImage src={clusterImage(c)} alt={c.canonical_title} sizes="(max-width: 767px) 100vw, (max-width: 1279px) 62vw, 700px" />
                <div className="news-story__body">
                  <div className="news-story__meta">
                    <span className="news-story__source">{outletName(c.articles[0]?.source_domain)}</span>
                    <span className="news-story__dot" aria-hidden="true">·</span>
                    <time dateTime={new Date(c.last_updated * 1000).toISOString()}>{timeAgo(c.last_updated)}</time>
                    {c.breaking && <Badge variant="fake">BREAKING</Badge>}
                  </div>
                  <h3 className="news-story__headline">{c.canonical_title}</h3>
                  {clusterSummary(c) && <p className="news-story__summary">{clusterSummary(c)}</p>}
                  <SourceLine cluster={c} />
                  <div className="news-story__actions">
                    <Button size="sm" onClick={() => navigate('/analyze', { state: { payload: { mode: 'text', text: c.canonical_title } } })}>VERIFY</Button>
                    <a className="news-story__link" href={c.articles[0]?.url} target="_blank" rel="noreferrer">
                      <Button size="sm" variant="secondary">Open source <ExternalLink size={13} /></Button>
                    </a>
                    <Button size="sm" variant="ghost" onClick={() => setExpanded(expanded === c.story_id ? null : c.story_id)}>
                      View coverage ({c.source_count})
                    </Button>
                  </div>
                  {expanded === c.story_id && (
                    <Coverage cluster={c} onClose={() => setExpanded(null)} quick={quick} setQuick={setQuick} onFull={() => navigate('/analyze', { state: { payload: { mode: 'text', text: c.canonical_title } } })} />
                  )}
                </div>
              </article>
            ))}
          </div>

          <div className="span-4 news-rail">
            <Card className="news-rail__card">
              <div className="news-rail__head">
                <h3 className="text-h3">Trending now</h3>
                <span className="text-caption">Most covered</span>
              </div>
              {(feed.trending ?? []).length === 0 && <p className="text-caption">Trending stories are being calculated...</p>}
              <ol className="trending">
                {(feed.trending ?? []).map((t, i) => (
                  <li key={t.story_id} className="trending__item">
                    <span className="trending__rank" aria-hidden="true">{String(i + 1).padStart(2, '0')}</span>
                    <ArticleImage src={clusterImage(t)} alt="" sizes="72px" variant="thumb" />
                    <div className="trending__text">
                      <p className="trending__title">{t.canonical_title}</p>
                      <span className="text-caption">
                        {t.source_count} article{t.source_count > 1 ? 's' : ''} · {t.independent_source_count} source{t.independent_source_count > 1 ? 's' : ''}{t.breaking ? ' · BREAKING' : ''}
                      </span>
                    </div>
                  </li>
                ))}
              </ol>
            </Card>

            <Card style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <h3 className="text-h3">What we know</h3>
              {(feed.clusters[0] ? <WhatWeKnow cluster={feed.clusters[0]} /> : <p className="text-caption">Coverage summaries appear as clusters form.</p>)}
            </Card>

            <Card>
              <Badge variant="neutral">Note</Badge>
              <p className="text-caption" style={{ marginTop: 8 }}>Appearing in Live News means recent coverage was detected — it does not mean TruthScan verified the story. Run VERIFY for an evidence-based assessment.</p>
            </Card>
          </div>
        </div>
      )}
    </div>
  )
}

const STATUS_META = {
  VERIFIED: { emoji: '🟢', label: 'Verified', color: 'var(--green)', variant: 'verified' },
  UNCLEAR: { emoji: '🟡', label: 'Unclear', color: 'var(--amber)', variant: 'uncertain' },
  MISLEADING: { emoji: '🟠', label: 'Misleading', color: '#D97E36', variant: 'fake' },
  FALSE: { emoji: '🔴', label: 'False', color: 'var(--red)', variant: 'fake' },
}

function MisinformationCard({ topic }) {
  const [open, setOpen] = useState(false)
  const [evidence, setEvidence] = useState(null)
  const meta = STATUS_META[topic.status] ?? STATUS_META.UNCLEAR
  const lead = topic.articles?.[0]
  return (
    <Card className="misinfo-card">
      <div className="misinfo-card__head">
        <Flame size={16} aria-hidden="true" style={{ color: meta.color }} />
        <h3 className="news-story__headline" style={{ margin: 0 }}>{topic.topic}</h3>
      </div>
      <p className="text-caption">
        {topic.article_count} article{topic.article_count !== 1 ? 's' : ''} · {topic.source_count} source{topic.source_count !== 1 ? 's' : ''}
        {topic.last_updated ? ` · latest update ${timeAgo(topic.last_updated)}` : ''}
      </p>
      <div className="misinfo-card__status">
        <Badge variant={meta.variant}>{meta.emoji} {meta.label}</Badge>
        {topic.confidence != null && <span className="text-caption">Confidence: {Math.round(topic.confidence * 100)}%</span>}
      </div>
      <div className="misinfo-card__why">
        <span className="text-meta">Why trending?</span>
        <ul>
          {(topic.reasons ?? []).map((r, i) => <li key={i} className="text-caption">{r}</li>)}
        </ul>
      </div>
      <div className="news-story__actions">
        <Button size="sm" variant="secondary" onClick={() => setOpen(!open)}>{open ? 'Hide Analysis' : 'View Analysis'}</Button>
      </div>
      {open && (
        <div className="coverage">
          <h4 className="text-h3">Related articles</h4>
          <ul className="coverage__list">
            {(topic.articles ?? []).map((a) => (
              <li key={a.id} className="coverage__row">
                <span className="coverage__source">{outletName(a.source_domain)}</span>
                <a className="coverage__title" href={a.url} target="_blank" rel="noreferrer">{a.title}</a>
                <span className="text-caption">{timeAgo(a.published_at)}</span>
                {a.ml && <Badge variant={a.ml.prediction === 'likely_fake' ? 'fake' : a.ml.prediction === 'likely_real' ? 'verified' : 'uncertain'}>{Math.round((a.ml.fake_probability ?? 0) * 100)}% fake</Badge>}
              </li>
            ))}
          </ul>
          <div style={{ marginTop: 12 }}>
            {!evidence && (
              <Button size="sm" variant="ghost" disabled={!lead} onClick={async () => {
                try {
                  const res = await quickVerify(lead.id)
                  setEvidence({ result: res })
                } catch (e) {
                  setEvidence({ error: e.message })
                }
              }}>Load article evidence</Button>
            )}
            {evidence?.result && (
              <div>
                <p className="text-caption">
                  Evidence analysis on lead article: <strong>{evidence.result.overall_verdict}</strong> · {Math.round((evidence.result.confidence ?? 0) * 100)}% confidence · {evidence.result.analysis_summary?.sources_analyzed ?? 0} sources · {evidence.result.analysis_summary?.fact_checks ?? 0} fact checks
                </p>
                {(evidence.result.supporting_sources ?? []).slice(0, 2).map((s, i) => (
                  <p key={i} className="text-caption"><a className="coverage__title" href={s.url} target="_blank" rel="noreferrer">{s.title}</a> — {s.source}</p>
                ))}
                {(evidence.result.contradicting_sources ?? []).slice(0, 2).map((s, i) => (
                  <p key={i} className="text-caption"><a className="coverage__title" href={s.url} target="_blank" rel="noreferrer">{s.title}</a> — {s.source}</p>
                ))}
              </div>
            )}
            {evidence?.error && <p className="text-caption" style={{ color: 'var(--red)' }}>{evidence.error}</p>}
          </div>
        </div>
      )}
    </Card>
  )
}

function SourceLine({ cluster }) {
  if (cluster.source_count <= 1) return null
  const domains = [...new Set(cluster.articles.map((a) => a.source_domain))]
  return (
    <div className="news-story__coverage">
      <Layers size={13} aria-hidden="true" />
      <span className="news-story__coverage-list">{domains.slice(0, 4).map(outletName).join(' · ')}</span>
      <span className="news-story__coverage-count">
        <Users size={13} aria-hidden="true" />
        {cluster.independent_source_count} independent source{cluster.independent_source_count > 1 ? 's' : ''}
      </span>
    </div>
  )
}

function Coverage({ cluster, quick, setQuick, onFull }) {
  return (
    <div className="coverage">
      <h4 className="text-h3">Coverage comparison</h4>
      <ul className="coverage__list">
        {cluster.articles.map((a) => (
          <li key={a.id} className="coverage__row">
            <span className="coverage__source">{outletName(a.source_domain)}</span>
            <a className="coverage__title" href={a.url} target="_blank" rel="noreferrer">{a.title}</a>
            <span className="text-caption" title={new Date(a.published_at * 1000).toLocaleString()}>{timeAgo(a.published_at)}</span>
          </li>
        ))}
      </ul>
      <QuickCheck article={cluster.articles[0]} onFull={onFull} quick={quick} setQuick={setQuick} />
    </div>
  )
}

function WhatWeKnow({ cluster }) {
  const confirmed = cluster.independent_source_count >= 3 ? cluster.articles.slice(0, 3).map((a) => a.title) : []
  const developing = cluster.independent_source_count === 2 ? cluster.articles.slice(0, 3).map((a) => a.title) : []
  const uncertain = cluster.independent_source_count <= 1 ? cluster.articles.slice(0, 3).map((a) => a.title) : []
  if (cluster.independent_source_count <= 0) {
    return <p className="text-caption">Evidence summaries will appear when enough independent coverage is available.</p>
  }
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      <Group title="Confirmed" items={confirmed} marker="✓" color="var(--green)" />
      <Group title="Developing" items={developing} marker="⚠" color="var(--amber)" />
      <Group title="Unverified" items={uncertain} marker="?" color="var(--text-muted)" />
    </div>
  )
}

function Group({ title, items, marker, color }) {
  if (!items.length) return null
  return (
    <div>
      <span style={{ color, fontWeight: 700, fontSize: 13 }}>{marker} {title}</span>
      {items.map((t, i) => <p key={i} className="text-caption" style={{ color: 'var(--text-secondary)' }}>{t}</p>)}
    </div>
  )
}

function QuickCheck({ article, onFull, quick, setQuick }) {
  const state = quick[article.id]
  return (
    <div className="quick-check">
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
        <Button size="sm" variant="secondary" disabled={state?.loading} onClick={async () => {
          setQuick((p) => ({ ...p, [article.id]: { loading: true } }))
          try {
            const res = await quickVerify(article.id)
            setQuick((p) => ({ ...p, [article.id]: { result: res } }))
          } catch (e) {
            setQuick((p) => ({ ...p, [article.id]: { error: e.message } }))
          }
        }}>{state?.loading ? 'Checking…' : 'Quick Check'}</Button>
        <Button size="sm" variant="ghost" onClick={onFull}>Run Full Analysis →</Button>
      </div>
      {state?.result && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
          <Badge variant={state.result.overall_verdict?.includes('FALSE') ? 'fake' : state.result.overall_verdict === 'UNVERIFIED' ? 'uncertain' : 'verified'}>{VERDICT_LABEL[state.result.overall_verdict] ?? state.result.overall_verdict}</Badge>
          <span className="text-caption">{Math.round((state.result.confidence ?? 0) * 100)}% confidence · Evidence coverage: {state.result.evidence_coverage}</span>
        </div>
      )}
      {state?.error && <p className="text-caption" style={{ color: 'var(--red)' }}>{state.error}</p>}
    </div>
  )
}
