import { useEffect, useMemo, useState } from 'react'
import { getDelivery, getVoices, narrate, synthesize } from '../api.js'
import { hasTags, plainText } from '../markup.js'
import StyleEditor from './StyleEditor.jsx'

const MAX_RESULTS = 5
const MAX_STYLED_PACE = 1.5 // /narrate accepts a pace of 0.5 to 1.5
const NO_STYLE = { styles: [], intensity: 1 }

export default function TtsTab({ online, maxChars }) {
  const [voices, setVoices] = useState([])
  const [voice, setVoice] = useState('af_heart')
  const [text, setText] = useState('Hello! This is Phonara, speaking from your own computer.')
  const [speed, setSpeed] = useState(1)
  const [catalog, setCatalog] = useState(null)
  const [whole, setWhole] = useState(NO_STYLE)
  const [problem, setProblem] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [results, setResults] = useState([])

  useEffect(() => {
    if (!online) return
    getVoices().then(setVoices).catch(() => {})
    getDelivery().then((d) => setCatalog(d.engines.kokoro ?? null)).catch(() => {})
  }, [online])

  const groups = useMemo(() => {
    const byLang = {}
    for (const v of voices) (byLang[v.language] ||= []).push(v)
    return byLang
  }, [voices])

  const trimmed = text.trim()
  const styled = whole.styles.length > 0 || hasTags(text)
  const canGenerate = online && !busy && trimmed.length > 0 && text.length <= maxChars && !problem

  async function generate() {
    setBusy(true)
    setError('')
    try {
      const r = styled
        ? await narrate({
            script: trimmed,
            voice,
            styles: whole.styles,
            intensity: whole.intensity,
            pace: Math.min(speed, MAX_STYLED_PACE),
          })
        : await synthesize({ text: trimmed, voice, speed })
      const voiceName = voices.find((v) => v.id === voice)?.name ?? voice
      const entry = { ...r, id: crypto.randomUUID(), voiceName, snippet: plainText(trimmed).slice(0, 80) }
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

      <StyleEditor
        value={text}
        onChange={setText}
        catalog={catalog}
        engine="kokoro"
        whole={whole}
        onWholeChange={setWhole}
        maxChars={maxChars}
        onProblem={setProblem}
      />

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
          <input type="range" aria-label="Speed" min="0.5" max="2" step="0.05" value={speed} onChange={(e) => setSpeed(Number(e.target.value))} />
          {styled && (
            <small className="muted">
              For text without a style of its own{speed > MAX_STYLED_PACE ? ' (limited to 1.5× in a styled script)' : ''}.
            </small>
          )}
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
