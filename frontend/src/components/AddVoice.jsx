import { useRef, useState } from 'react'
import { addClonedVoice } from '../api.js'

const MIN_SECONDS = 2
const MAX_SECONDS = 12

function readDuration(file) {
  return new Promise((resolve) => {
    const url = URL.createObjectURL(file)
    const audio = new Audio()
    audio.preload = 'metadata'
    audio.onloadedmetadata = () => {
      URL.revokeObjectURL(url)
      resolve(Number.isFinite(audio.duration) ? audio.duration : null)
    }
    audio.onerror = () => {
      URL.revokeObjectURL(url)
      resolve(null)
    }
    audio.src = url
  })
}

export default function AddVoice({ online, onAdded }) {
  const [name, setName] = useState('')
  const [refText, setRefText] = useState('')
  const [file, setFile] = useState(null)
  const [duration, setDuration] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [done, setDone] = useState('')
  const [consent, setConsent] = useState(false)
  const fileInput = useRef(null)

  async function pickFile(e) {
    const f = e.target.files?.[0] ?? null
    setFile(f)
    setDuration(f ? await readDuration(f) : null)
    setDone('')
  }

  const lengthProblem =
    duration !== null && (duration < MIN_SECONDS || duration > MAX_SECONDS)
      ? `This clip is ${duration.toFixed(1)} s. Use ${MIN_SECONDS} to ${MAX_SECONDS} seconds.`
      : ''
  const canSave = online && !busy && name.trim() && refText.trim().length >= 3 && file && !lengthProblem && consent

  async function save() {
    setBusy(true)
    setError('')
    setDone('')
    try {
      const voice = await addClonedVoice({ name: name.trim(), refText: refText.trim(), file })
      setDone(`Saved “${voice.name}”.`)
      setName('')
      setRefText('')
      setFile(null)
      setDuration(null)
      setConsent(false)
      if (fileInput.current) fileInput.current.value = ''
      onAdded(voice)
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="subcard">
      <h3>1. Add a voice</h3>
      <p className="muted">
        Use a clean recording of one person, {MIN_SECONDS} to {MAX_SECONDS} seconds, with no music or background noise.
        Type exactly what is said in it.
      </p>

      <label className="field">
        <span>Voice name</span>
        <input value={name} maxLength={40} onChange={(e) => setName(e.target.value)} placeholder="e.g. My voice" />
      </label>

      <label className="field">
        <span>Reference recording</span>
        <input ref={fileInput} type="file" accept="audio/*,.wav,.mp3,.m4a,.flac,.ogg" onChange={pickFile} />
        {file && duration !== null && !lengthProblem && <small className="ok">Clip length: {duration.toFixed(1)} s ✓</small>}
        {lengthProblem && <small className="warn">{lengthProblem}</small>}
      </label>

      <label className="field">
        <span>What is said in the recording (exact words)</span>
        <textarea value={refText} maxLength={400} rows={3} onChange={(e) => setRefText(e.target.value)} placeholder="Type the exact words spoken in the clip." />
      </label>

      <label className="consent">
        <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        <span>I own this voice, or the speaker has given me permission to clone it.</span>
      </label>

      <div className="actions">
        <button className="primary" onClick={save} disabled={!canSave}>
          {busy ? 'Saving…' : 'Save voice'}
        </button>
        {done && <small className="ok">{done}</small>}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  )
}
