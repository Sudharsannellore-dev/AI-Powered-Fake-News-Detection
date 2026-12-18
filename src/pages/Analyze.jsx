import { useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { Card, SectionHeader, Badge, Button, ErrorState } from '../components/ui'
import { AlertTriangle } from 'lucide-react'
import AnalysisInput from '../components/AnalysisInput'
import ResultsView from '../components/ResultsView'
import { analyzeText, analyzeUrl, analyzeFile, withFallback } from '../api'

export default function Analyze() {
  const location = useLocation()
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(location.state?.result ?? null)
  const [lastPayload, setLastPayload] = useState(location.state?.payload ?? null)
  const ran = useRef(false)

  const run = async (payload) => {
    setLastPayload(payload)
    setLoading(true)
    setError(null)
    setResult(null)
    try {
      const data = await withFallback(() =>
        payload.mode === 'text' ? analyzeText(payload.text)
        : payload.mode === 'url' ? analyzeUrl(payload.url)
        : analyzeFile(payload.file))
      setResult(data)
    } catch (err) {
      setError(err.message ?? 'Something went wrong. Please try again.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    const payload = location.state?.payload
    if (payload && !ran.current) {
      ran.current = true
      run(payload)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  if (loading) {
    return (
      <div className="page">
        <SectionHeader eyebrow="Verification" title="Analyze content" description="Running the verification pipeline." />
        <Card>
          <p className="text-h3" style={{ marginBottom: 16 }}>Running verification pipeline…</p>
          <ol style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {['Extracting claims', 'Searching existing fact checks', 'Searching news coverage', 'Finding primary sources', 'Comparing evidence', 'Checking contradictions', 'Evaluating source quality', 'Running ML content analysis', 'Generating verification report'].map((s, i) => (
              <li key={s} style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <span className="spinner" style={{ width: 14, height: 14, borderWidth: 2 }} />
                <span className="text-caption" style={{ color: 'var(--text-primary)' }}>{i + 1}. {s}</span>
              </li>
            ))}
          </ol>
        </Card>
      </div>
    )
  }

  if (result) {
    return (
      <div className="page">
        <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
          <Button variant="secondary" size="sm" onClick={() => setResult(null)}>New analysis</Button>
        </div>
        <ResultsView data={result} />
      </div>
    )
  }

  return (
    <div className="page">
      <SectionHeader eyebrow="Verification" title="Analyze content" description="Paste a headline, article URL, or full text to run a verification check." />
      <div className="grid">
        <div className="span-8" style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
          <AnalysisInput onAnalyze={run} loading={loading} />
          {error && (
            <Card>
              <ErrorState
                icon={<AlertTriangle size={20} />}
                title="We couldn't complete the analysis"
                description={error}
                action={<Button size="sm" onClick={() => lastPayload && run(lastPayload)}>Try Again</Button>}
              />
            </Card>
          )}
        </div>
        <div className="span-4" style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
          <Card style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <h3 className="text-h3">How it works</h3>
            <ol style={{ display: 'flex', flexDirection: 'column', gap: 10, paddingLeft: 18, listStyle: 'decimal', color: 'var(--text-secondary)', fontSize: 'var(--fs-caption)', lineHeight: 1.6 }}>
              <li>Paste a claim, headline, or article.</li>
              <li>TruthScan cross-checks sources and signals.</li>
              <li>Review a verdict with an evidence breakdown.</li>
            </ol>
          </Card>
          <Card>
            <Badge variant="info">Note</Badge>
            <p className="text-caption" style={{ marginTop: 8 }}>Model predictions return UNCERTAIN below the configured confidence threshold. Results depend on the trained model in backend/artifacts.</p>
          </Card>
        </div>
      </div>
    </div>
  )
}
