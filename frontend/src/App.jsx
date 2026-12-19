import { useEffect, useState } from 'react'
import { getHealth } from './api.js'
import TtsTab from './components/TtsTab.jsx'
import CloneTab from './components/CloneTab.jsx'

function useBackendStatus() {
  const [status, setStatus] = useState({ state: 'checking', info: null })
  useEffect(() => {
    let stopped = false
    const check = async () => {
      try {
        const info = await getHealth()
        if (!stopped) setStatus({ state: info.status === 'ok' ? 'ok' : 'loading', info })
      } catch {
        if (!stopped) setStatus({ state: 'offline', info: null })
      }
    }
    check()
    const timer = setInterval(check, 5000)
    return () => {
      stopped = true
      clearInterval(timer)
    }
  }, [])
  return status
}

const STATUS_TEXT = {
  checking: 'Connecting…',
  ok: 'Ready',
  loading: 'Loading the voice model…',
  offline: 'Backend offline. Start the server (scripts\\start_server.ps1).',
}

export default function App() {
  const status = useBackendStatus()
  const [tab, setTab] = useState('tts')
  const online = status.state === 'ok'

  return (
    <div className="app">
      <header className="header">
        <div>
          <h1>Phonara</h1>
        </div>
        <div className={`status status-${status.state}`} title={STATUS_TEXT[status.state]}>
          <span className="dot" />
          {STATUS_TEXT[status.state]}
        </div>
      </header>

      <nav className="tabs" role="tablist">
        <button role="tab" aria-selected={tab === 'tts'} className={tab === 'tts' ? 'tab active' : 'tab'} onClick={() => setTab('tts')}>
          Text to Speech
        </button>
        <button role="tab" aria-selected={tab === 'clone'} className={tab === 'clone' ? 'tab active' : 'tab'} onClick={() => setTab('clone')}>
          Voice Cloning
        </button>
      </nav>

      {/* Both tabs stay mounted so their state (text, results, running jobs) survives switching. */}
      <main>
        <div hidden={tab !== 'tts'}>
          <TtsTab online={online} maxChars={status.info?.max_chars ?? 5000} />
        </div>
        <div hidden={tab !== 'clone'}>
          <CloneTab online={online} maxChars={status.info?.clone_max_chars ?? 1000} />
        </div>
      </main>
    </div>
  )
}
