import { useEffect, useState } from 'react'
import './App.css'

type ReadyState = 'checking' | 'ready' | 'backend-down'

function App() {
  const [ready, setReady] = useState<ReadyState>('checking')

  useEffect(() => {
    let cancelled = false
    fetch('/readyz')
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then(() => {
        if (!cancelled) setReady('ready')
      })
      .catch(() => {
        if (!cancelled) setReady('backend-down')
      })
    return () => {
      cancelled = true
    }
  }, [])

  return (
    <main className="nv-main">
      <h1>NetVision</h1>
      <p className="nv-tag">Enterprise network monitoring — synthetic telemetry lab</p>
      <p className="nv-status" data-state={ready}>
        API:{' '}
        {ready === 'checking' && 'checking /readyz…'}
        {ready === 'ready' && 'ready (database ok)'}
        {ready === 'backend-down' && 'not reachable — start with python -m app.main'}
      </p>
      <p className="nv-phase">Phase 2 scaffold · full dashboard arrives in Phase 6</p>
    </main>
  )
}

export default App
