const API_BASE = import.meta.env.VITE_API_BASE ?? 'http://127.0.0.1:8000'

async function handle(resp) {
  if (!resp.ok) {
    let message = 'Something went wrong. Please try again.'
    try {
      const body = await resp.json()
      if (body?.detail) message = typeof body.detail === 'string' ? body.detail : 'Invalid request.'
    } catch { /* keep default */ }
    const err = new Error(message)
    err.status = resp.status
    throw err
  }
  return resp.json()
}

export async function analyzeText(text) {
  return handle(await fetch(`${API_BASE}/api/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  }))
}

export async function analyzeUrl(url) {
  return handle(await fetch(`${API_BASE}/api/analyze/url`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url }),
  }))
}

export async function analyzeFile(file) {
  const form = new FormData()
  form.append('file', file)
  return handle(await fetch(`${API_BASE}/api/analyze/file`, { method: 'POST', body: form }))
}

export async function getHistory() {
  return handle(await fetch(`${API_BASE}/api/history`))
}

export async function getAnalysis(id) {
  return handle(await fetch(`${API_BASE}/api/analysis/${id}`))
}

const newsRequests = new Map()

export function getNews({ category = 'All', region = 'Global', q = '' } = {}) {
  const params = new URLSearchParams({ category, region, q })
  const url = `${API_BASE}/api/news/latest?${params}`
  const pending = newsRequests.get(url)
  if (pending) return pending
  const request = fetch(url).then(handle).finally(() => newsRequests.delete(url))
  newsRequests.set(url, request)
  return request
}

export async function getStory(id) {
  return handle(await fetch(`${API_BASE}/api/news/story/${id}`))
}

export async function quickVerify(articleId) {
  return handle(await fetch(`${API_BASE}/api/news/${articleId}/verify`, { method: 'POST' }))
}

export class BackendUnavailable extends Error {
  constructor() {
    super('Analysis service is unavailable. Start the backend with: uvicorn backend.app.main:app --port 8000')
    this.name = 'BackendUnavailable'
  }
}

export async function withFallback(fn) {
  try {
    return await fn()
  } catch (err) {
    if (err instanceof TypeError) throw new BackendUnavailable()
    throw err
  }
}
