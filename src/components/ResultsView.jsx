import { CheckCircle2 } from 'lucide-react'
import { Badge } from './ui'

const verdictMeta = {
  REAL: { variant: 'verified', color: 'var(--green)', label: 'VERIFIED' },
  'MOSTLY REAL': { variant: 'verified', color: 'var(--green)', label: 'MOSTLY VERIFIED' },
  'MIXED / MISLEADING': { variant: 'uncertain', color: 'var(--amber)', label: 'MISLEADING' },
  'MOSTLY FALSE': { variant: 'fake', color: 'var(--red)', label: 'MOSTLY FALSE' },
  FALSE: { variant: 'fake', color: 'var(--red)', label: 'FALSE' },
  UNVERIFIED: { variant: 'uncertain', color: 'var(--amber)', label: 'UNVERIFIED' },
  'INSUFFICIENT EVIDENCE': { variant: 'neutral', color: 'var(--text-muted)', label: 'UNVERIFIED — INSUFFICIENT EVIDENCE' },
}

const claimVerdictVariant = { SUPPORTED: 'verified', CONTRADICTED: 'fake', MIXED: 'uncertain', 'PARTIALLY SUPPORTED': 'uncertain', UNVERIFIED: 'neutral' }

function fmtTime(ts) {
  if (!ts) return '—'
  try {
    const s = String(ts)
    const d = /^\d{14}T/.test(s) ? new Date(`${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6, 8)}T${s.slice(9, 11)}:${s.slice(11, 13)}:${s.slice(13, 15)}Z`) : new Date(s)
    return isNaN(d) ? String(ts) : d.toLocaleString()
  } catch { return String(ts) }
}

export default function ResultsView({ data }) {
  const v = verdictMeta[data?.overall_verdict] ?? verdictMeta.UNVERIFIED
  const confidence = Math.round((data?.confidence ?? 0) * 100)
  const meta = data?.article_metadata ?? {}
  const s = data?.analysis_summary ?? {}
  const headline = meta.title || 'Untitled article'

  return (
    <div className="report">
      {/* Headline */}
      <header className="report__header">
        <span className="text-meta">TruthScan Verification Report</span>
        <h1 className="report__headline">{headline}</h1>
        <p className="text-caption">
          {meta.source ? `${meta.source} · ` : ''}{meta.word_count ?? '—'} words · Evidence checked {data?.timestamp ? new Date(data.timestamp).toLocaleString() : '—'} · Coverage: {data?.evidence_coverage ?? '—'}
        </p>
      </header>

      {/* Verdict */}
      <section className="report__verdict">
        <span className="text-meta">Final verdict</span>
        <div style={{ display: 'flex', alignItems: 'center', gap: 20, flexWrap: 'wrap' }}>
          <h2 className="report__verdict-title" style={{ color: v.color }}>{v.label}</h2>
          <Badge variant={v.variant}>{confidence}% confidence</Badge>
        </div>
        <p className="report__summary">{data?.executive_summary ?? 'No summary available.'}</p>
        {data?.note && <p className="report__summary" style={{ color: 'var(--text-secondary)' }}>{data.note}</p>}
        {data?.evidence_coverage === 'NONE' && (
          <p className="report__summary" style={{ color: 'var(--red)' }}>
            UNVERIFIED — Insufficient Evidence. No reliable fact-checks or authoritative sources could be retrieved for this article. It should not be treated as confirmed or as false.
          </p>
        )}
      </section>

      {/* Analysis summary */}
      <section className="report__stats">
        {[
          ['Claims Checked', s.claims_checked ?? 0],
          ['Verified', s.verified ?? 0],
          ['Contradicted', s.contradicted ?? 0],
          ['Unverified', s.unverified ?? 0],
          ['Sources Analyzed', s.sources_analyzed ?? 0],
        ].map(([label, value]) => (
          <div key={label} className="report__stat">
            <span className="text-meta">{label}</span>
            <p className="text-h2">{value}</p>
          </div>
        ))}
      </section>

      {/* Why */}
      <section className="report__section">
        <h2 className="text-h2">Why We Reached This Conclusion</h2>
        {(data?.reasoning_paragraphs ?? []).map((p, i) => (
          <p key={i} className="report__paragraph">{p}</p>
        ))}
      </section>

      {/* Explainable AI */}
      {data?.explainability && (() => {
        const x = data.explainability
        const ev = x.evidence ?? {}
        return (
          <section className="report__section">
            <h2 className="text-h2">Explainable AI &mdash; Why This Verdict</h2>

            <div className="xai-hero">
              <div><span className="text-meta">Verdict</span><p className="xai-value">{x.verdict}</p></div>
              <div><span className="text-meta">Confidence</span><p className="xai-value">{x.confidence_pct}%</p></div>
              <div><span className="text-meta">Risk level</span><p className="xai-value">{x.risk_level}</p></div>
            </div>

            <h3 className="text-h3">Why?</h3>
            <ol className="xai-reasons">
              {(x.reasons ?? []).map((r, i) => <li key={i}>{r}</li>)}
            </ol>

            <h3 className="text-h3">Key factors the model noticed</h3>
            {(x.important_factors ?? []).length === 0 && <p className="text-caption">No distinctive token-level signals were recorded.</p>}
            <ul className="xai-factors">
              {(x.important_factors ?? []).map((f, i) => (
                <li key={i}><code>&quot;{f.term}&quot;</code> <span>&rarr; {f.tag}</span></li>
              ))}
            </ul>

            <h3 className="text-h3">Claim analysis</h3>
            {(x.claim_analysis ?? []).length === 0 && <p className="text-caption">No factual claims were extracted.</p>}
            {(x.claim_analysis ?? []).map((c, i) => (
              <p key={i} className="xai-claim">&ldquo;{c.claim}&rdquo; <span className={`xai-status xai-status--${c.status === 'Supported' || c.status === 'Partially supported' ? 'ok' : c.status === 'Contradicted' ? 'bad' : c.status === 'Mixed' ? 'warn' : 'muted'}`}>&rarr; {c.status}</span></p>
            ))}

            {(x.suspicious_claims ?? []).length > 0 && (
              <>
                <h3 className="text-h3">Suspicious claims</h3>
                {x.suspicious_claims.map((c, i) => (
                  <p key={i} className="xai-claim">&ldquo;{c.claim}&rdquo; &mdash; {c.verdict}. {c.reason}</p>
                ))}
              </>
            )}

            <h3 className="text-h3">Evidence used</h3>
            <h4 className="claim__h">&#x1F7E2; Supporting</h4>
            {(ev.supporting ?? []).length === 0 && <p className="text-caption">Not enough reliable evidence was found to confidently verify this claim.</p>}
            {(ev.supporting ?? []).map((e, i) => (
              <p key={i} className="claim__ev">{e.source} &mdash; <em>{e.headline}</em>. {e.summary} <a href={e.url} target="_blank" rel="noreferrer" style={{ color: 'var(--accent)' }}>Open</a></p>
            ))}
            <h4 className="claim__h">&#x1F534; Contradicting</h4>
            {(ev.contradicting ?? []).length === 0 && <p className="text-caption">No contradicting evidence was retrieved.</p>}
            {(ev.contradicting ?? []).map((e, i) => (
              <p key={i} className="claim__ev">{e.source} &mdash; <em>{e.headline}</em>. {e.summary} <a href={e.url} target="_blank" rel="noreferrer" style={{ color: 'var(--accent)' }}>Open</a></p>
            ))}
            <h4 className="claim__h">&#x1F7E1; Unclear</h4>
            {(ev.unclear ?? []).length === 0 && <p className="text-caption">No unclear evidence was retrieved.</p>}
            {(ev.unclear ?? []).map((e, i) => (
              <p key={i} className="claim__ev">{e.source} &mdash; <em>{e.headline}</em>. {e.summary} <a href={e.url} target="_blank" rel="noreferrer" style={{ color: 'var(--accent)' }}>Open</a></p>
            ))}

            <h3 className="text-h3">Source credibility</h3>
            <p className="report__paragraph">
              {x.source_credibility?.assessment}: {x.source_credibility?.independent_sources ?? 0} independent source(s) across {x.source_credibility?.total_sources ?? 0} retrieved source(s), average credibility {x.source_credibility?.average_credibility ?? 0}.
            </p>

            <h3 className="text-h3">Language &amp; sensationalism</h3>
            <p className="report__paragraph">
              Sensational terms: {(x.language_indicators?.sensational_terms ?? []).join(', ') || 'none detected'}.
              Absolute claims: {(x.language_indicators?.absolute_claims ?? []).join(', ') || 'none detected'}.
              Supportive phrasing: {(x.language_indicators?.supportive_phrases ?? []).join(', ') || 'none detected'}.
              Exclamation marks: {x.language_indicators?.exclamation_marks ?? 0}.
              ALL-CAPS words: {(x.language_indicators?.all_caps_words ?? []).join(', ') || 'none'}.
            </p>

            <h3 className="text-h3">Final explanation</h3>
            <p className="xai-summary">{x.final_summary}</p>
          </section>
        )
      })()}

      {/* Claims */}
      <section className="report__section">
        <h2 className="text-h2">Claims Analyzed</h2>
        {(data?.claims ?? []).map((c, i) => (
          <article key={i} className="claim">
            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, alignItems: 'flex-start' }}>
              <p className="claim__text">{c.claim}</p>
              <Badge variant={claimVerdictVariant[c.verdict] ?? 'neutral'}>{c.verdict}</Badge>
            </div>
            <p className="text-caption" style={{ color: 'var(--text-muted)' }}>{c.claim_type ? `${c.claim_type} · ` : ''}Confidence {Math.round(c.confidence * 100)}%</p>
            {(c.evidence ?? []).filter((e) => e.match === 'SUPPORTS').length > 0 && (
              <div>
                <h4 className="claim__h">Supporting evidence</h4>
                {(c.evidence ?? []).filter((e) => e.match === 'SUPPORTS').map((e) => (
                  <p key={e.url} className="claim__ev">• {e.source} — <em>{e.title}</em> ({fmtTime(e.published)}) <a href={e.url} target="_blank" rel="noreferrer" style={{ color: 'var(--accent)' }}>Open Source →</a></p>
                ))}
              </div>
            )}
            {(c.evidence ?? []).filter((e) => e.match === 'CONTRADICTS').length > 0 && (
              <div>
                <h4 className="claim__h">Contradicting evidence</h4>
                {(c.evidence ?? []).filter((e) => e.match === 'CONTRADICTS').map((e) => (
                  <p key={e.url} className="claim__ev">• {e.source} — <em>{e.title}</em> ({fmtTime(e.published)}) <a href={e.url} target="_blank" rel="noreferrer" style={{ color: 'var(--accent)' }}>Open Source →</a></p>
                ))}
              </div>
            )}
            {(!c.evidence || c.evidence.length === 0) && (
              <p className="text-caption" style={{ color: 'var(--text-muted)' }}>No relevant evidence found for this claim. It remains unverified.</p>
            )}
          </article>
        ))}
      </section>

      {/* Related live news */}
      <section className="report__section">
        <h2 className="text-h2">Latest Related Coverage</h2>
        {(data?.related_news ?? []).length === 0 && <p className="text-caption">No related coverage was retrieved.</p>}
        {(data?.related_news ?? []).map((r, i) => (
          <div key={i} className="related-row">
            <div style={{ flex: 1, minWidth: 0 }}>
              <a href={r.url} target="_blank" rel="noreferrer" style={{ fontWeight: 600, fontSize: 15, color: 'var(--text-primary)' }}>{r.title ?? r.source}</a>
              <p className="text-caption" style={{ color: 'var(--text-muted)' }}>{r.source} · {fmtTime(r.published)} · {r.match}</p>
            </div>
          </div>
        ))}
      </section>

      {/* Fact checks & primary */}
      <div className="grid">
        <section className="span-6 report__section">
          <h2 className="text-h2">Fact-Check Results</h2>
          {(data?.fact_checks ?? []).length === 0 && <p className="text-caption">No matching fact-checks were found. This does not indicate the claim is false.</p>}
          {(data?.fact_checks ?? []).map((f, i) => (
            <div key={i} className="related-row">
              <a href={f.url} target="_blank" rel="noreferrer" style={{ fontWeight: 600 }}>{f.title ?? f.claimReviewed}</a>
              <p className="text-caption" style={{ color: 'var(--text-muted)' }}>{f.publisher} · {f.rating} · {f.reviewDate ?? ''}</p>
            </div>
          ))}
        </section>
        <section className="span-6 report__section">
          <h2 className="text-h2">Primary Sources</h2>
          {(data?.primary_sources ?? []).length === 0 && <p className="text-caption">No primary source located for this article.</p>}
          {(data?.primary_sources ?? []).map((p, i) => (
            <div key={i} className="related-row">
              <a href={p.url} target="_blank" rel="noreferrer" style={{ fontWeight: 600 }}>{p.title}</a>
              <p className="text-caption" style={{ color: 'var(--text-muted)' }}>{p.source} · {p.source_type} · {fmtTime(p.published)}</p>
            </div>
          ))}
        </section>
      </div>

      {/* ML + trace */}
      <div className="grid">
        <section className="span-6 report__section">
          <h2 className="text-h2">ML Content Analysis</h2>
          <p className="report__paragraph">
            Model: {data?.ml_analysis?.model ?? '—'}. Misinformation-like language probability: {data?.fake_probability != null ? `${Math.round(data.fake_probability * 100)}%` : '—'}. The ML layer informed the assessment but did not override the evidence.
          </p>
          {data?.numeric_conflicts?.length > 0 && (
            <div>
              <h3 className="text-h3">Numerical discrepancies</h3>
              {data.numeric_conflicts.map((n, i) => (
                <p key={i} className="text-caption">• “{n.claim}” — claimed {n.claimed.join(', ')}, evidence shows {n.found_in_evidence === 'none' ? 'no matching figures' : n.found_in_evidence.join(', ')}</p>
              ))}
            </div>
          )}
        </section>
        <section className="span-6 report__section">
          <h2 className="text-h2">How TruthScan Analyzed This</h2>
          {(data?.trace ?? []).map((t, i) => (
            <p key={i} className="trace-line"><CheckCircle2 size={14} color="var(--green)" /> {t}</p>
          ))}
        </section>
      </div>
    </div>
  )
}
