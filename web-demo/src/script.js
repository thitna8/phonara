// Reads a script with [style]...[/] tags. A port of backend/script_markup.py (same rules, same messages):
// tags do not nest, "\[" is a literal bracket, and only lower-case letter-first words are tags.
import { checkStyles, combine } from './delivery.js'

const TOKEN = /(\\\[)|(\[\/\])|\[([a-z][a-z0-9-]*(?:\+[a-z][a-z0-9-]*)*)((?:\s+(?:intensity|pace)=\d{1,3})*)\]/g
const OPTION = /(intensity|pace)=(\d{1,3})/g

export class ScriptError extends Error {
  constructor(message, position, script, showLine = true) {
    const line = script.slice(0, position).split('\n').length
    super(showLine ? `${message} (line ${line})` : message)
    this.position = position
    this.line = line
  }
}

export const NO_SELECTION = { styles: [], intensity: 1, pace: 1 }

/** The concrete controls for a selection of styles. */
export const selectionDelivery = (selection) => combine(selection.styles, selection.intensity, selection.pace)

function tagSelection(match, script) {
  const styles = match[3].split('+')
  try {
    checkStyles(styles)
  } catch (error) {
    throw new ScriptError(error.message, match.index, script)
  }
  let intensity = 1
  let pace = 1
  for (const [, name, raw] of match[4].matchAll(OPTION)) {
    const value = Number(raw)
    if (name === 'intensity') {
      if (value < 0 || value > 100) throw new ScriptError('intensity must be between 0 and 100', match.index, script)
      intensity = value / 100
    } else {
      if (value < 50 || value > 150) throw new ScriptError('pace must be between 50 and 150', match.index, script)
      pace = value / 100
    }
  }
  return { styles, intensity, pace }
}

/**
 * Split a script into sections: { text, start, end, tagged, selection }. Text outside any tag gets
 * `fallback` (the whole-script style). Throws ScriptError, with a line number, for broken tags.
 */
export function parseScript(script, fallback = NO_SELECTION) {
  try {
    checkStyles(fallback.styles)
  } catch (error) {
    throw new ScriptError(error.message, 0, script, false)
  }
  const sections = []
  let buffer = []
  let bufferStart = 0
  let open = null
  let openAt = 0
  let pos = 0

  const flush = (end) => {
    const text = buffer.join('')
    buffer = []
    if (text.trim()) sections.push({ text, selection: open ?? fallback, start: bufferStart, end, tagged: open !== null })
  }

  for (const m of script.matchAll(TOKEN)) {
    buffer.push(script.slice(pos, m.index))
    pos = m.index + m[0].length
    if (m[1]) {
      buffer.push('[')
    } else if (m[2]) {
      if (open === null) throw new ScriptError('Found [/] with no style open before it', m.index, script)
      flush(m.index)
      open = null
      bufferStart = pos
    } else {
      if (open !== null) throw new ScriptError('A style is already open here. Close it with [/] first', m.index, script)
      flush(m.index)
      open = tagSelection(m, script)
      openAt = m.index
      bufferStart = pos
    }
  }
  buffer.push(script.slice(pos))
  if (open !== null) throw new ScriptError('This style is never closed. Add [/] where it should end', openAt, script)
  flush(script.length)
  return sections
}
