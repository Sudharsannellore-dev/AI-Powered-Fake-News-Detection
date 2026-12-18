import { useState } from 'react'
import { Search, UploadCloud, FileText } from 'lucide-react'
import { Tabs, Button, Input, Textarea } from './ui'

const MAX_CHARS = 5000

export default function AnalysisInput({ onAnalyze, loading = false }) {
  const [tab, setTab] = useState('text')
  const [text, setText] = useState('')
  const [dragging, setDragging] = useState(false)
  const [file, setFile] = useState(null)
  const [url, setUrl] = useState('')

  return (
    <div className="analysis-card">
      <Tabs
        tabs={[
          { id: 'text', label: 'Paste Text' },
          { id: 'url', label: 'Enter URL' },
          { id: 'file', label: 'Upload File' },
        ]}
        value={tab}
        onChange={setTab}
      />

      <div className="analysis-card__body">
        {tab === 'text' && (
          <>
            <Textarea
              value={text}
              onChange={(e) => setText(e.target.value.slice(0, MAX_CHARS))}
              placeholder="Paste the news article text here..."
              rows={7}
              aria-label="Article text"
            />
            <div className="analysis-card__meta">
              <select className="select" aria-label="Language" defaultValue="auto">
                <option value="auto">Auto-detect language</option>
                <option value="en">English</option>
                <option value="es">Spanish</option>
                <option value="fr">French</option>
                <option value="de">German</option>
                <option value="hi">Hindi</option>
              </select>
              <span className="text-caption">{text.length.toLocaleString()} / {MAX_CHARS.toLocaleString()}</span>
            </div>
            <Button size="lg" style={{ width: '100%' }} disabled={loading || !text.trim()} onClick={() => onAnalyze({ mode: 'text', text })}>{loading ? 'Analyzing…' : 'Analyze News →'}</Button>
          </>
        )}

        {tab === 'url' && (
          <>
            <Input placeholder="Paste article URL..." aria-label="Article URL" icon={<Search size={16} />} value={url} onChange={(e) => setUrl(e.target.value)} />
            <Button size="lg" style={{ width: '100%' }} disabled={loading || !url.trim()} onClick={() => onAnalyze({ mode: 'url', url })}>{loading ? 'Analyzing…' : 'Analyze URL →'}</Button>
          </>
        )}

        {tab === 'file' && (
          <>
            <div
              className={`dropzone ${dragging ? 'dropzone--active' : ''}`}
              onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => { e.preventDefault(); setDragging(false); setFile(e.dataTransfer.files?.[0] ?? null) }}
              onClick={() => document.getElementById('truthscan-file')?.click()}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => e.key === 'Enter' && document.getElementById('truthscan-file')?.click()}
            >
              {file ? (
                <span style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8 }}>
                  <FileText size={22} color="var(--accent-hover)" />
                  <span className="text-h3">{file.name}</span>
                  <span className="text-caption">{(file.size / 1024).toFixed(0)} KB · Ready to analyze</span>
                </span>
              ) : (
                <>
                  <UploadCloud size={22} color="var(--text-muted)" />
                  <span className="text-h3">Drop your article here</span>
                  <span className="text-caption">or click to browse your files</span>
                </>
              )}
              <input
                id="truthscan-file"
                type="file"
                accept=".pdf,.txt,.docx"
                hidden
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
            </div>
            <div className="analysis-card__meta" style={{ justifyContent: 'space-between' }}>
              <span className="text-caption">Supported: PDF, TXT, DOCX</span>
              <span className="text-caption">Max size: 10 MB</span>
            </div>
            <Button size="lg" style={{ width: '100%' }} disabled={loading || !file} onClick={() => onAnalyze({ mode: 'file', file })}>{loading ? 'Analyzing…' : 'Analyze File →'}</Button>
          </>
        )}
      </div>
    </div>
  )
}
