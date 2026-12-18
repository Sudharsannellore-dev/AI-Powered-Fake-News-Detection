export const historyData = [
  { id: 1, title: 'Government announces ₹50,000 reward for citizens', domain: 'newsdaily.in', prediction: 'fake', confidence: 93.7, model: 'RoBERTa', date: new Date(Date.now() - 2 * 3600e3), saved: true },
  { id: 2, title: 'WHO confirms new vaccination guidance for adults', domain: 'who.int', prediction: 'real', confidence: 98.2, model: 'RoBERTa', date: new Date(Date.now() - 26 * 3600e3), saved: true },
  { id: 3, title: 'Viral clip shows old wildfire, not recent floods', domain: 'apnews.com', prediction: 'fake', confidence: 88.4, model: 'DistilBERT', date: new Date(Date.now() - 3 * 86400e3), saved: false },
  { id: 4, title: 'RBI holds repo rate steady at 6.5%', domain: 'thehindu.com', prediction: 'real', confidence: 91.3, model: 'RoBERTa', date: new Date(Date.now() - 5 * 86400e3), saved: true },
  { id: 5, title: "Study claims screen time rewires children's brains", domain: 'healthblog.example', prediction: 'uncertain', confidence: 57.6, model: 'DistilBERT', date: new Date(Date.now() - 8 * 86400e3), saved: false },
  { id: 6, title: 'Market rally follows verified quarterly earnings', domain: 'bloomberg.com', prediction: 'real', confidence: 84.9, model: 'RoBERTa', date: new Date(Date.now() - 12 * 86400e3), saved: false },
]

export function formatTime(date) {
  const diff = Date.now() - date.getTime()
  const h = Math.floor(diff / 3600e3)
  if (h < 1) return 'Just now'
  if (h < 24) return `${h} hour${h > 1 ? 's' : ''} ago`
  const d = Math.floor(h / 24)
  return `${d} day${d > 1 ? 's' : ''} ago`
}

export const predictionMeta = {
  fake: { label: 'LIKELY FAKE', variant: 'fake', filter: 'Likely Fake' },
  real: { label: 'LIKELY REAL', variant: 'verified', filter: 'Likely Real' },
  uncertain: { label: 'UNCERTAIN', variant: 'uncertain', filter: 'Uncertain' },
}
