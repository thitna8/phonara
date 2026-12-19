import { useEffect, useMemo, useState } from 'react'
import { getVoices, synthesize } from '../api.js'

const MAX_RESULTS = 5

export default function TtsTab({ online, maxChars }) {
  const [voices, setVoices] = useState([])
  const [voice, setVoice] = useState('af_heart')
  const [text, setText] = useState('Hello! This is Phonara, speaking from your own computer.')
  const [speed, setSpeed] = useState(1)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [results, setResults] = useState([])

  useEffect(() => {
    if (!online) return
    getVoices().then(setVoices).catch(() => {})
  }, [online])

  const groups = useMemo(() => {
    const byLang = {}
    for (const v of voices) (byLang[v.language] ||= []).push(v)
    return byLang
  }, [voices])

  const trimmed = text.trim()
  const canGenerate = online && !busy && trimmed.length > 0 && text.length <= maxChars

  async function generate() {
    setBusy(true)
    setError('')
    try {
      const r = await synthesize({ text: trimmed, voice, speed })
      const voiceName = voices.find((v) => v.id === voice)?.name ?? voice
      const entry = { ...r, id: crypto.randomUUID(), voiceName, snippet: trimmed.slice(0, 80) }
      setResults((prev) => {
        const next = [entry, ...prev]
        next.slice(MAX_RESULTS).forEach((old) => URL.revokeObjectURL(old.url))
        return next.slice(0, MAX_RESULTS)
      })
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card">
      <h2>Text to Speech</h2>

      <label className="field">
        <span>Text</span>
        <textarea value={text} onChange={(e) => setText(e.target.value)} rows={7} placeholder="Type or paste what you want spoken…" />
        <small className={text.length > maxChars ? 'warn' : 'muted'}>
          {text.length.toLocaleString()} / {maxChars.toLocaleString()} characters
        </small>
      </label>

      <div className="row">
        <label className="field grow">
          <span>Voice</span>
          <select value={voice} onChange={(e) => setVoice(e.target.value)}>
            {Object.entries(groups).map(([lang, list]) => (
              <optgroup key={lang} label={lang === 'en-US' ? 'American English' : 'British English'}>
                {list.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.name}
                  </option>
                ))}
              </optgroup>
            ))}
            {voices.length === 0 && <option value="af_heart">Heart (US female)</option>}
          </select>
        </label>

        <label className="field grow">
          <span>Speed: {speed.toFixed(2)}×</span>
          <input type="range" min="0.5" max="2" step="0.05" value={speed} onChange={(e) => setSpeed(Number(e.target.value))} />
        </label>
      </div>

      <div className="actions">
        <button className="primary" onClick={generate} disabled={!canGenerate}>
          {busy ? 'Generating…' : 'Generate speech'}
        </button>
        {!online && <small className="muted">Waiting for the backend…</small>}
      </div>

      {error && <p className="error" role="alert">{error}</p>}

      {results.length > 0 && (
        <div className="results">
          <h3>Results</h3>
          {results.map((r, i) => (
            <div className="result" key={r.id}>
              <div className="result-head">
                <strong>{r.voiceName}</strong>
                <small className="muted">
                  {r.audioSeconds.toFixed(1)} s of audio, made in {r.generationSeconds.toFixed(1)} s
                </small>
              </div>
              <p className="snippet">{r.snippet}{r.snippet.length >= 80 ? '…' : ''}</p>
              <audio controls src={r.url} autoPlay={i === 0} />
              <a className="button" href={r.url} download={r.filename}>
                Download WAV
              </a>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}
