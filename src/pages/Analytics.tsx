import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { excluded, setExcluded } from '../lib/analytics'

/** A direct visit to #/exclude opts out before any tracked screen mounts. */
export function AnalyticsPage({ exclude = false }: { exclude?: boolean }) {
  const [off, setOff] = useState(excluded)
  const navigate = useNavigate()

  useEffect(() => {
    document.title = 'Analytics · CBB Scores'
    if (exclude) {
      setOff(setExcluded(true))
      navigate('/analytics', { replace: true })
    }
  }, [exclude, navigate])

  return (
    <main className="analytics">
      <h1>Site analytics</h1>
      <p>CBB Scores uses Umami to count visits, traffic sources and player comparisons. Search text and filters stay out of analytics.</p>
      <p role="status">
        {off === null ? 'Couldn’t access your browser settings. Allow site storage and try again.'
          : off ? 'Your visits in this browser are excluded.' : 'Your visits in this browser can be counted.'}
      </p>
      <p>This setting applies to this browser only. Set it separately on other devices and in the home-screen app.</p>
      <button className="prominent-button" onClick={() => setOff(setExcluded(!off))}>
        {off ? 'Allow analytics' : 'Exclude my visits'}
      </button>
      <a href="#/scores">Back to scores</a>
    </main>
  )
}
