// The style editor of the demo page: highlight text, pick styles, apply. Plain DOM code. The tag editing
// itself (wrapping a selection, splitting sections) is shared with the full app: frontend/src/markup.js.
import { buildTag, hasTags, restyle } from '../../frontend/src/markup.js'
import { STYLES, STYLE_BY_ID, conflictsOf } from './delivery.js'
import { ScriptError, parseScript } from './script.js'

const NO_STYLE = { styles: [], intensity: 1 }

/**
 * Wire the editor to the elements of index.html. `els` holds them by name. `onChange` runs after
 * anything that can change whether and how the script can be generated. Returns { state, refresh }.
 */
export function createEditor(els, onChange = () => {}) {
  let picked = []
  let whole = NO_STYLE
  let selection = { start: 0, end: 0 }
  let problem = ''

  const names = (ids) => ids.map((id) => STYLE_BY_ID[id]?.name ?? id).join(' + ')
  const hasSelection = () => els.text.value.slice(selection.start, selection.end).trim().length > 0
  const blocked = (id) => !picked.includes(id) && picked.some((p) => conflictsOf(p).includes(id))
  const blockedBy = (id) => picked.find((p) => conflictsOf(p).includes(id))

  const chips = STYLES.map((style) => {
    const button = document.createElement('button')
    button.type = 'button'
    button.className = 'chip'
    button.textContent = style.name
    button.addEventListener('click', () => {
      picked = picked.includes(style.id) ? picked.filter((p) => p !== style.id) : [...picked, style.id]
      refresh()
    })
    els.chips.append(button)
    return { style, button }
  })

  function showChips() {
    for (const { style, button } of chips) {
      const on = picked.includes(style.id)
      button.classList.toggle('on', on)
      button.setAttribute('aria-pressed', String(on))
      button.disabled = blocked(style.id)
      button.title = blocked(style.id) ? `Does not combine with ${STYLE_BY_ID[blockedBy(style.id)].name}` : style.blurb
    }
  }

  function showButtons() {
    els.apply.disabled = !hasSelection() || picked.length === 0
    els.useWhole.disabled = picked.length === 0
    els.remove.disabled = !hasSelection()
  }

  function showWhole() {
    els.wholeLine.hidden = whole.styles.length === 0
    if (whole.styles.length === 0) return
    const percent = whole.intensity < 1 ? ` · ${Math.round(whole.intensity * 100)}%` : ''
    els.wholeText.textContent = `${names(whole.styles)}${percent}`
  }

  const sectionLabel = ({ selection: s }) => {
    let text = s.styles.length ? names(s.styles) : 'Default'
    if (s.intensity < 1) text += ` · ${Math.round(s.intensity * 100)}%`
    if (s.pace !== 1) text += ` · pace ${Math.round(s.pace * 100)}%`
    return text
  }

  function showSections() {
    els.sections.replaceChildren()
    problem = ''
    const script = els.text.value
    if (script.trim()) {
      try {
        for (const section of parseScript(script, { ...whole, pace: 1 })) {
          const button = document.createElement('button')
          button.type = 'button'
          button.className = section.tagged ? 'section tagged' : 'section'
          button.title = 'Select this section in the text'
          const first = section.selection.styles[0]
          if (first) button.style.setProperty('--hue', String((STYLES.findIndex((s) => s.id === first) * 47) % 360))
          const label = document.createElement('strong')
          label.textContent = sectionLabel(section)
          const snippet = document.createElement('span')
          const body = section.text.trim()
          snippet.textContent = body.length > 40 ? `${body.slice(0, 40)}…` : body
          button.append(label, snippet)
          button.addEventListener('click', () => {
            els.text.focus()
            els.text.setSelectionRange(section.start, section.end)
            readSelection()
          })
          els.sections.append(button)
        }
      } catch (error) {
        if (!(error instanceof ScriptError)) throw error
        problem = error.message
        els.sections.replaceChildren()
      }
    }
    els.sections.hidden = els.sections.childElementCount === 0
    els.problem.textContent = problem
    els.problem.hidden = !problem
  }

  function refresh() {
    els.intensityLabel.textContent = `Intensity: ${els.intensity.value}%`
    els.paceLabel.textContent = `Pace: ${els.pace.value}%`
    showChips()
    showButtons()
    showWhole()
    showSections()
    onChange()
  }

  function readSelection() {
    selection = { start: els.text.selectionStart, end: els.text.selectionEnd }
    showButtons()
  }

  function change(tag) {
    const result = restyle(els.text.value, selection.start, selection.end, tag)
    if (result.error) {
      els.note.textContent = result.error
      return
    }
    els.note.textContent = ''
    els.text.value = result.text
    els.text.focus()
    els.text.setSelectionRange(result.start, result.end)
    selection = { start: result.start, end: result.end }
    refresh()
  }

  els.text.addEventListener('input', () => {
    readSelection()
    refresh()
  })
  for (const event of ['select', 'keyup', 'mouseup']) els.text.addEventListener(event, readSelection)
  els.intensity.addEventListener('input', refresh)
  els.pace.addEventListener('input', refresh)
  els.apply.addEventListener('click', () => change(buildTag(picked, Number(els.intensity.value), Number(els.pace.value))))
  els.remove.addEventListener('click', () => change(null))
  els.useWhole.addEventListener('click', () => {
    whole = { styles: [...picked], intensity: Number(els.intensity.value) / 100 }
    refresh()
  })
  els.clearWhole.addEventListener('click', () => {
    whole = NO_STYLE
    refresh()
  })

  refresh()
  return {
    refresh,
    /** What the page needs to know to generate: is the text styled, is it valid, and the whole-script style. */
    state: () => ({ styled: whole.styles.length > 0 || hasTags(els.text.value), problem, whole }),
  }
}
