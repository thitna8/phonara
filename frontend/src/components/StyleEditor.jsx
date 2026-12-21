import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { parseScript } from '../api.js'
import { buildTag, restyle, toStringOffset } from '../markup.js'

const PARSE_DELAY_MS = 350

/**
 * One text box where parts of a script get a delivery style: highlight text, pick styles, apply.
 * Styles are stored in the text as [style]...[/] tags. `catalog` is one engine's entry from
 * GET /delivery ({ controls, styles }); it is null until loaded, and then only the box shows.
 * `whole` ({ styles, intensity }) is the style for all text that has no tag of its own.
 */
export default function StyleEditor({ value, onChange, catalog, engine, whole, onWholeChange, maxChars, onProblem }) {
  const box = useRef(null)
  const pending = useRef(null)
  const [picked, setPicked] = useState([])
  const [intensity, setIntensity] = useState(100)
  const [pace, setPace] = useState(100)
  const [sel, setSel] = useState({ start: 0, end: 0 })
  const [note, setNote] = useState('')
  const [parsed, setParsed] = useState({ sections: [], problem: '' })

  const styles = useMemo(() => catalog?.styles ?? [], [catalog])
  const byId = useMemo(() => Object.fromEntries(styles.map((s) => [s.id, s])), [styles])
  const canPace = catalog?.controls.includes('speed')
  const wholeKey = whole.styles.join('+')

  // Re-read the script on the backend a moment after typing stops, to draw the sections and catch errors.
  const empty = !value.trim()
  useEffect(() => {
    if (!catalog || empty) return
    let stale = false
    const timer = setTimeout(() => {
      parseScript({ script: value, styles: wholeKey ? wholeKey.split('+') : [], intensity: whole.intensity, engine })
        .then((r) => {
          if (!stale) setParsed(r.ok ? { sections: r.sections, problem: '' } : { sections: [], problem: r.error.message })
        })
        .catch(() => {})
    }, PARSE_DELAY_MS)
    return () => {
      stale = true
      clearTimeout(timer)
    }
  }, [catalog, empty, value, wholeKey, whole.intensity, engine])

  const sections = empty ? [] : parsed.sections
  const problem = empty ? '' : parsed.problem
  useEffect(() => {
    onProblem?.(problem)
  }, [problem, onProblem])

  // After a restyle the new text is rendered first, then the highlight is put back on the styled part.
  useLayoutEffect(() => {
    if (!pending.current || !box.current) return
    const { start, end } = pending.current
    pending.current = null
    box.current.focus()
    box.current.setSelectionRange(start, end)
  }, [value])

  const blocked = (id) => !picked.includes(id) && picked.some((p) => byId[p]?.conflicts.includes(id) || byId[id]?.conflicts.includes(p))
  const conflictNote = (id) => {
    const other = picked.find((p) => byId[p]?.conflicts.includes(id) || byId[id]?.conflicts.includes(p))
    return other ? `Does not combine with ${byId[other].name}` : byId[id].blurb
  }
  const toggle = (id) => setPicked((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]))

  const hasSelection = value.slice(sel.start, sel.end).trim().length > 0
  const readSelection = (e) => setSel({ start: e.target.selectionStart, end: e.target.selectionEnd })

  function change(tag) {
    const r = restyle(value, sel.start, sel.end, tag)
    if (r.error) {
      setNote(r.error)
      return
    }
    setNote('')
    pending.current = { start: r.start, end: r.end }
    setSel({ start: r.start, end: r.end })
    onChange(r.text)
  }

  function showSection(section) {
    const start = toStringOffset(value, section.start)
    const end = toStringOffset(value, section.end)
    box.current.focus()
    box.current.setSelectionRange(start, end)
    setSel({ start, end })
  }

  const nameList = (ids) => ids.map((id) => byId[id]?.name ?? id).join(' + ')
  const label = (s) => {
    let text = s.styles.length ? nameList(s.styles) : 'Default'
    if (s.intensity < 1) text += ` · ${Math.round(s.intensity * 100)}%`
    if (s.pace !== 1) text += ` · pace ${Math.round(s.pace * 100)}%`
    return text
  }
  const hue = (s) => (s.styles.length ? (Math.max(0, styles.findIndex((x) => x.id === s.styles[0])) * 47) % 360 : null)

  return (
    <div className="editor">
      <label className="field">
        <span>Text</span>
        <textarea
          ref={box}
          value={value}
          onChange={(e) => {
            onChange(e.target.value)
            readSelection(e)
          }}
          onSelect={readSelection}
          rows={9}
          placeholder="Type or paste what you want spoken…"
        />
        <small className={value.length > maxChars ? 'warn' : 'muted'}>
          {value.length.toLocaleString()} / {maxChars.toLocaleString()} characters
        </small>
      </label>

      {catalog && (
        <div className="style-panel">
          <p className="muted hint">Highlight some text, choose one or more styles, then press Apply to selection.</p>
          <div className="chips" role="group" aria-label="Delivery styles">
            {styles.map((s) => (
              <button
                key={s.id}
                type="button"
                className={picked.includes(s.id) ? 'chip on' : 'chip'}
                aria-pressed={picked.includes(s.id)}
                disabled={blocked(s.id)}
                title={conflictNote(s.id)}
                onClick={() => toggle(s.id)}
              >
                {s.name}
              </button>
            ))}
          </div>

          <div className="row">
            <label className="field grow">
              <span>Intensity: {intensity}%</span>
              <input type="range" aria-label="Intensity" min="0" max="100" step="5" value={intensity} onChange={(e) => setIntensity(Number(e.target.value))} />
            </label>
            {canPace && (
              <label className="field grow">
                <span>Pace: {pace}%</span>
                <input type="range" aria-label="Pace" min="50" max="150" step="5" value={pace} onChange={(e) => setPace(Number(e.target.value))} />
              </label>
            )}
          </div>

          <div className="actions">
            <button
              type="button"
              className="primary"
              disabled={!hasSelection || picked.length === 0}
              onClick={() => change(buildTag(picked, intensity, canPace ? pace : 100))}
            >
              Apply to selection
            </button>
            <button
              type="button"
              disabled={picked.length === 0}
              onClick={() => onWholeChange({ styles: picked, intensity: intensity / 100 })}
            >
              Use for whole script
            </button>
            <button type="button" disabled={!hasSelection} onClick={() => change(null)}>
              Remove style from selection
            </button>
          </div>
          {note && <p className="muted" role="status">{note}</p>}
        </div>
      )}

      {whole.styles.length > 0 && (
        <p className="whole">
          <strong>Whole script:</strong> {nameList(whole.styles)}
          {whole.intensity < 1 ? ` · ${Math.round(whole.intensity * 100)}%` : ''}{' '}
          <small className="muted">(text without a style of its own)</small>{' '}
          <button type="button" className="link" onClick={() => onWholeChange({ styles: [], intensity: 1 })}>
            Clear
          </button>
        </p>
      )}

      {sections.length > 0 && (
        <div className="sections" aria-label="Script sections">
          {sections.map((s) => (
            <button
              key={s.start}
              type="button"
              className={s.tagged ? 'section tagged' : 'section'}
              style={hue(s) === null ? undefined : { '--hue': hue(s) }}
              onClick={() => showSection(s)}
              title="Select this section in the text"
            >
              <strong>{label(s)}</strong>
              <span>{s.text.trim().slice(0, 40)}{s.text.trim().length > 40 ? '…' : ''}</span>
            </button>
          ))}
        </div>
      )}

      {problem && <p className="error" role="alert">{problem}</p>}
    </div>
  )
}
