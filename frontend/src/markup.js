// Helpers for the [style]...[/] script markup. They mirror the backend parser (backend/script_markup.py):
// a tag is "[style1+style2 intensity=0..100 pace=50..150]", it is closed by "[/]", tags do not nest,
// and "\[" is a literal bracket. All offsets here are plain JavaScript string offsets.

const TOKEN = /(\\\[)|(\[\/\])|\[([a-z][a-z0-9-]*(?:\+[a-z][a-z0-9-]*)*)((?:\s+(?:intensity|pace)=\d{1,3})*)\]/g

function tokens(text) {
  const found = []
  for (const m of text.matchAll(TOKEN)) {
    const kind = m[1] ? 'escape' : m[2] ? 'close' : 'open'
    found.push({ kind, start: m.index, end: m.index + m[0].length })
  }
  return found
}

/** The tag text for a choice of styles. Intensity and pace are percentages; 100 is left out. */
export function buildTag(styles, intensity = 100, pace = 100) {
  let tag = styles.join('+')
  if (intensity !== 100) tag += ` intensity=${Math.round(intensity)}`
  if (pace !== 100) tag += ` pace=${Math.round(pace)}`
  return `[${tag}]`
}

/** True when the text contains any style tag (an opening or a closing one). */
export const hasTags = (text) => tokens(text).some((t) => t.kind !== 'escape')

/** The text as it will be spoken: tags removed, escaped brackets turned back into brackets. */
export function plainText(text) {
  let out = ''
  let pos = 0
  for (const t of tokens(text)) {
    out += text.slice(pos, t.start)
    if (t.kind === 'escape') out += '['
    pos = t.end
  }
  return out + text.slice(pos)
}

// Split the text into pieces of content: tagged ones carry their opening tag, the rest have tag null.
// Returns null when the tags are broken (stray close, nested open, never closed).
function structure(text) {
  const all = tokens(text)
  const pieces = []
  const add = (tag, a, b) => {
    if (b > a) pieces.push({ tag, a, b })
  }
  let pos = 0
  let open = null
  for (const t of all) {
    if (t.kind === 'escape') continue
    if (t.kind === 'open') {
      if (open) return null
      add(null, pos, t.start)
      open = { tag: text.slice(t.start, t.end), a: t.end }
    } else {
      if (!open) return null
      add(open.tag, open.a, t.start)
      open = null
    }
    pos = t.end
  }
  if (open) return null
  add(null, pos, text.length)
  return { pieces, tokens: all }
}

const wrapPiece = (tag, content) => (tag && content.trim() ? `${tag}${content}[/]` : content)

/**
 * Give the selected text a new tag, or remove styling from it when `tag` is null. Parts of an
 * existing tagged section that lie outside the selection keep their own tag. Returns
 * { text, start, end } with the new selection, or { error }.
 */
export function restyle(text, selStart, selEnd, tag) {
  let s = Math.min(selStart, selEnd)
  let e = Math.max(selStart, selEnd)
  while (s < e && /\s/.test(text[s])) s++
  while (e > s && /\s/.test(text[e - 1])) e--
  if (s >= e) return { error: 'Select some text first.' }
  const layout = structure(text)
  if (!layout) return { error: 'Fix the tag problem shown below first.' }
  for (const t of layout.tokens) {
    if (s > t.start && s < t.end) s = t.start
    if (e > t.start && e < t.end) e = t.end
  }
  const hits = []
  layout.pieces.forEach((p, i) => {
    if (Math.max(p.a, s) < Math.min(p.b, e)) hits.push(i)
  })
  if (hits.length === 0) return { error: 'Select some text first.' }

  const { pieces } = layout
  const first = pieces[hits[0]]
  const last = pieces[hits.at(-1)]
  const part = (p, from, to) => wrapPiece(p.tag, text.slice(from, to))
  const inside = hits.map((i) => text.slice(Math.max(pieces[i].a, s), Math.min(pieces[i].b, e))).join('')

  let out = ''
  for (const p of pieces.slice(0, hits[0])) out += part(p, p.a, p.b)
  out += part(first, first.a, Math.max(first.a, s))
  const start = out.length + (tag ? tag.length : 0)
  out += tag ? `${tag}${inside}[/]` : inside
  out += part(last, Math.min(last.b, e), last.b)
  for (const p of pieces.slice(hits.at(-1) + 1)) out += part(p, p.a, p.b)
  return { text: out, start, end: start + inside.length }
}

/** Convert an offset counted in code points (as Python does) to a JavaScript string offset. */
export function toStringOffset(text, codePoints) {
  let units = 0
  let count = 0
  for (const ch of text) {
    if (count === codePoints) break
    units += ch.length
    count++
  }
  return units
}
