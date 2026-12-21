import { useEffect, useState } from 'react'
import { cloneJobAudioUrl, deleteClonedVoice, getClonedVoices, getCloneJobs, getDelivery, startCloneJob } from '../api.js'
import { plainText } from '../markup.js'
import AddVoice from './AddVoice.jsx'
import StyleEditor from './StyleEditor.jsx'

const PRESETS = {
  fast: { label: 'Fast (8 steps)', nfe_step: 8, cfg_strength: 0 },
  balanced: { label: 'Balanced (12 steps)', nfe_step: 12, cfg_strength: 0 },
  best: { label: 'Best quality (16 steps + guidance, about 3× slower)', nfe_step: 16, cfg_strength: 2 },
}

const NO_STYLE = { styles: [], intensity: 1 }
const META_KEY = 'phonara.cloneJobMeta'

function loadMeta() {
  try {
    return JSON.parse(localStorage.getItem(META_KEY) || '{}')
  } catch {
    return {}
  }
}

function saveMeta(meta) {
  try {
    localStorage.setItem(META_KEY, JSON.stringify(meta))
  } catch {
    /* storage unavailable: labels are cosmetic only */
  }
}

// Which voice should be selected after the list changes: the one just added, else keep the current one.
const pickSelected = (list, current, preferred) =>
  preferred || (list.some((v) => v.id === current) ? current : list[0]?.id || '')

export default function CloneTab({ online, maxChars }) {
  const [voices, setVoices] = useState([])
  const [selected, setSelected] = useState('')
  const [confirmDelete, setConfirmDelete] = useState('')
  const [text, setText] = useState('This is my cloned voice, generated on my own computer.')
  const [preset, setPreset] = useState('fast')
  const [speed, setSpeed] = useState(1)
  const [catalog, setCatalog] = useState(null)
  const [whole, setWhole] = useState(NO_STYLE)
  const [problem, setProblem] = useState('')
  const [jobs, setJobs] = useState([])
  const [meta, setMeta] = useState(loadMeta)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function refreshVoices(selectId) {
    const list = await getClonedVoices()
    setVoices(list)
    setSelected((cur) => pickSelected(list, cur, selectId))
  }

  useEffect(() => {
    if (!online) return
    let stopped = false
    getClonedVoices()
      .then((list) => {
        if (stopped) return
        setVoices(list)
        setSelected((cur) => pickSelected(list, cur, ''))
      })
      .catch(() => {})
    return () => {
      stopped = true
    }
  }, [online])

  useEffect(() => {
    if (!online) return
    getDelivery().then((d) => setCatalog(d.engines.f5 ?? null)).catch(() => {})
  }, [online])

  // Poll the job list: quickly while something is running, slowly otherwise.
  const active = jobs.some((j) => j.status === 'queued' || j.status === 'running')
  useEffect(() => {
    if (!online) return
    let stopped = false
    let timer
    const tick = async () => {
      try {
        const list = await getCloneJobs()
        if (!stopped) setJobs(list)
      } catch {
        /* backend busy or restarting: try again next tick */
      }
      if (!stopped) timer = setTimeout(tick, active ? 2000 : 10000)
    }
    tick()
    return () => {
      stopped = true
      clearTimeout(timer)
    }
  }, [online, active])

  async function remove(id) {
    setError('')
    try {
      await deleteClonedVoice(id)
      setConfirmDelete('')
      await refreshVoices()
    } catch (e) {
      setError(e.message)
    }
  }

  const trimmed = text.trim()
  const canGenerate = online && !busy && selected && trimmed.length > 0 && text.length <= maxChars && !problem

  async function generate() {
    setBusy(true)
    setError('')
    try {
      const p = PRESETS[preset]
      const job = await startCloneJob({
        voice_id: selected,
        text: trimmed,
        nfe_step: p.nfe_step,
        cfg_strength: p.cfg_strength,
        speed,
        styles: whole.styles,
        intensity: whole.intensity,
      })
      const voiceName = voices.find((v) => v.id === selected)?.name ?? selected
      setMeta((prev) => {
        const next = { ...prev, [job.id]: { voiceName, snippet: plainText(trimmed).slice(0, 70) } }
        saveMeta(next)
        return next
      })
      setJobs((prev) => [job, ...prev])
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="card">
      <h2>Voice Cloning</h2>
      <p className="muted">
        Cloning is much slower than normal text to speech. On this PC a short sentence takes about half a minute to a
        minute, and it keeps working in the background while you do other things.
      </p>

      <AddVoice online={online} onAdded={(v) => refreshVoices(v.id)} />

      <div className="subcard">
        <h3>2. Your voices</h3>
        {voices.length === 0 && <p className="muted">No cloned voices yet. Add one above.</p>}
        <ul className="voice-list">
          {voices.map((v) => (
            <li key={v.id} className={v.id === selected ? 'voice selected' : 'voice'}>
              <label>
                <input type="radio" name="voice" checked={v.id === selected} onChange={() => setSelected(v.id)} />
                <span className="voice-name">{v.name}</span>
                <small className="muted">{v.duration.toFixed(1)} s</small>
              </label>
              <p className="snippet">“{v.ref_text}”</p>
              {confirmDelete === v.id ? (
                <span className="confirm">
                  Delete this voice?{' '}
                  <button className="danger" onClick={() => remove(v.id)}>Yes, delete</button>{' '}
                  <button onClick={() => setConfirmDelete('')}>Cancel</button>
                </span>
              ) : (
                <button className="link" onClick={() => setConfirmDelete(v.id)}>Delete</button>
              )}
            </li>
          ))}
        </ul>
      </div>

      <div className="subcard">
        <h3>3. Make speech in that voice</h3>
        <StyleEditor
          value={text}
          onChange={setText}
          catalog={catalog}
          engine="f5"
          whole={whole}
          onWholeChange={setWhole}
          maxChars={maxChars}
          onProblem={setProblem}
        />

        <div className="row">
          <label className="field grow">
            <span>Quality</span>
            <select value={preset} onChange={(e) => setPreset(e.target.value)}>
              {Object.entries(PRESETS).map(([key, p]) => (
                <option key={key} value={key}>{p.label}</option>
              ))}
            </select>
          </label>
          <label className="field grow">
            <span>Speed: {speed.toFixed(2)}×</span>
            <input type="range" aria-label="Speed" min="0.5" max="2" step="0.05" value={speed} onChange={(e) => setSpeed(Number(e.target.value))} />
          </label>
        </div>

        <div className="actions">
          <button className="primary" onClick={generate} disabled={!canGenerate}>
            {busy ? 'Starting…' : 'Generate in this voice'}
          </button>
          {!selected && <small className="muted">Add and select a voice first.</small>}
        </div>
        {error && <p className="error" role="alert">{error}</p>}
      </div>

      {jobs.length > 0 && (
        <div className="subcard">
          <h3>Recent clones</h3>
          {jobs.slice(0, 8).map((j) => (
            <JobCard key={j.id} job={j} info={meta[j.id]} />
          ))}
        </div>
      )}
    </section>
  )
}

function JobCard({ job, info }) {
  const pct = job.chunks_total > 0 ? Math.round((job.chunks_done / job.chunks_total) * 100) : 0
  return (
    <div className="result">
      <div className="result-head">
        <strong>{info?.voiceName ?? 'Cloned voice'}</strong>
        <span className={`badge badge-${job.status}`}>{job.status}</span>
      </div>
      {info?.snippet && <p className="snippet">{info.snippet}{info.snippet.length >= 70 ? '…' : ''}</p>}

      {job.status === 'queued' && <small className="muted">Waiting in line (position {job.queue_position ?? '?'}).</small>}

      {job.status === 'running' && (
        <>
          <div className="bar" aria-label="progress"><div className="bar-fill" style={{ width: `${Math.max(pct, 4)}%` }} /></div>
          <small className="muted">
            Working… {job.elapsed_seconds.toFixed(0)} s elapsed
            {job.chunks_total > 0 && ` · part ${Math.min(job.chunks_done + 1, job.chunks_total)} of ${job.chunks_total}`}
            {job.chunks_total === 0 && ' · loading the model (first time only)'}
          </small>
        </>
      )}

      {job.status === 'error' && <p className="error">{job.error}</p>}

      {job.status === 'done' && (
        <>
          <small className="muted">{job.audio_seconds?.toFixed(1)} s of audio, made in {job.elapsed_seconds.toFixed(0)} s</small>
          <audio controls src={cloneJobAudioUrl(job.id)} preload="none" />
          <a className="button" href={cloneJobAudioUrl(job.id)} download>Download WAV</a>
        </>
      )}
    </div>
  )
}
