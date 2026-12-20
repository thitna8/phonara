/** Small audio and text helpers. They are pure functions so they can be unit-tested without a browser. */

/**
 * Split text into pieces the speech model can handle: whole sentences packed together up to `maxChars`.
 * A sentence longer than `maxChars` is cut at a space.
 */
export function splitText(text, maxChars = 280) {
  const clean = text.replace(/\s+/g, ' ').trim()
  if (!clean) return []
  const sentences = clean.match(/[^.!?…]+[.!?…]+["')\]]*|[^.!?…]+$/g) ?? [clean]
  const chunks = []
  let current = ''
  const flush = () => {
    if (current) chunks.push(current)
    current = ''
  }
  for (const raw of sentences) {
    let s = raw.trim()
    while (s.length > maxChars) {
      let cut = s.lastIndexOf(' ', maxChars)
      if (cut < maxChars / 2) cut = maxChars
      flush()
      chunks.push(s.slice(0, cut).trim())
      s = s.slice(cut).trim()
    }
    if (!s) continue
    if (current && current.length + 1 + s.length > maxChars) flush()
    current = current ? `${current} ${s}` : s
  }
  flush()
  return chunks
}

/** Join several Float32Array clips into one, with `gapSeconds` of silence between them. */
export function concatAudio(parts, sampleRate, gapSeconds = 0.12) {
  const gap = Math.round(sampleRate * gapSeconds)
  const total = parts.reduce((n, p) => n + p.length, 0) + gap * Math.max(0, parts.length - 1)
  const out = new Float32Array(total)
  let offset = 0
  parts.forEach((p, i) => {
    out.set(p, offset)
    offset += p.length + (i < parts.length - 1 ? gap : 0)
  })
  return out
}

/** Encode mono float samples (-1..1) as a 16-bit PCM WAV file. */
export function encodeWav(samples, sampleRate) {
  const buffer = new ArrayBuffer(44 + samples.length * 2)
  const view = new DataView(buffer)
  const text = (offset, s) => [...s].forEach((c, i) => view.setUint8(offset + i, c.charCodeAt(0)))
  text(0, 'RIFF')
  view.setUint32(4, 36 + samples.length * 2, true)
  text(8, 'WAVE')
  text(12, 'fmt ')
  view.setUint32(16, 16, true) // fmt chunk size
  view.setUint16(20, 1, true) // PCM
  view.setUint16(22, 1, true) // mono
  view.setUint32(24, sampleRate, true)
  view.setUint32(28, sampleRate * 2, true) // bytes per second
  view.setUint16(32, 2, true) // bytes per frame
  view.setUint16(34, 16, true) // bits per sample
  text(36, 'data')
  view.setUint32(40, samples.length * 2, true)
  samples.forEach((v, i) => {
    const clipped = Math.max(-1, Math.min(1, v))
    view.setInt16(44 + i * 2, clipped < 0 ? clipped * 0x8000 : clipped * 0x7fff, true)
  })
  return buffer
}
