import { useNavigate } from 'react-router-dom'
import AnalysisInput from '../components/AnalysisInput'
import NewsGlobe from '../components/NewsGlobe'

export default function Home() {
  const navigate = useNavigate()
  return (
    <div className="page page--home">
      <section className="hero">
        <div className="hero__left">
          <span className="category-badge">AI-POWERED NEWS VERIFICATION</span>
          <h1 className="hero__title">Answers beyond <em>headlines.</em></h1>
          <p className="hero__desc">Analyze news articles, detect misinformation, and verify facts using trusted sources.</p>
          <AnalysisInput onAnalyze={(payload) => navigate('/analyze', { state: { payload } })} />
        </div>
        <div className="hero__right">
          <NewsGlobe />
        </div>
      </section>
    </div>
  )
}
