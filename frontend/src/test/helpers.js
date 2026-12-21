import { vi } from 'vitest'

export const HEALTH = {
  status: 'ok',
  model: 'Kokoro-82M',
  device: 'cpu',
  threads: 8,
  max_chars: 5000,
  clone_model_loaded: false,
  clone_max_chars: 1000,
}

export const VOICES = [
  { id: 'af_heart', name: 'Heart (US female)', language: 'en-US' },
  { id: 'am_adam', name: 'Adam (US male)', language: 'en-US' },
  { id: 'bf_emma', name: 'Emma (UK female)', language: 'en-GB' },
]

export const jsonResponse = (body, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

export const audioResponse = ({ filename = 'speech.wav', audioSeconds = 3.2, generationSeconds = 1.5 } = {}) =>
  new Response('RIFFfake', {
    status: 200,
    headers: {
      'Content-Type': 'audio/wav',
      'Content-Disposition': `attachment; filename="${filename}"`,
      'X-Audio-Seconds': String(audioSeconds),
      'X-Generation-Seconds': String(generationSeconds),
    },
  })

/**
 * Replace fetch with a small router. `routes` maps "METHOD /path" to a Response, a plain value
 * (sent as JSON) or a function returning either. Unknown routes answer 404 so mistakes are visible.
 * The returned mock has `.calls`: every request as { method, path, options }.
 */
export function mockFetch(routes) {
  const calls = []
  const fn = vi.fn(async (path, options = {}) => {
    const method = (options.method || 'GET').toUpperCase()
    calls.push({ method, path, options })
    const route = routes[`${method} ${path}`]
    if (route === undefined) return jsonResponse({ detail: `no mock for ${method} ${path}` }, 404)
    const result = typeof route === 'function' ? await route({ path, options }) : route
    return result instanceof Response ? result : jsonResponse(result)
  })
  fn.calls = calls
  fn.requests = (method, path) => calls.filter((c) => c.method === method && c.path === path)
  vi.stubGlobal('fetch', fn)
  return fn
}

const style = (id, name, conflicts = []) => ({ id, name, blurb: `${name} blurb`, conflicts, effect: {} })
const SIX = ['gain_db', 'pause', 'pitch', 'softness', 'speed', 'whisper']

/** A small /delivery answer: enough styles to test combining, conflicts and engines with fewer controls. */
export const DELIVERY = {
  engines: {
    kokoro: {
      controls: SIX,
      styles: [
        style('deep-mysterious', 'Deep & Mysterious'),
        style('low-ominous', 'Low & Ominous', ['excited']),
        style('excited', 'Excited', ['low-ominous']),
        style('whispering', 'Whispering'),
      ],
    },
    f5: { controls: SIX, styles: [style('whispering', 'Whispering')] },
  },
  pace: { min: 0.5, max: 1.5 },
  intensity: { min: 0, max: 1 },
}

export const parsed = (sections) => ({ ok: true, sections, sentences: sections.length })
export const section = (start, end, text, styles = [], extra = {}) => ({
  start, end, text, tagged: styles.length > 0, styles, intensity: 1, pace: 1, delivery: {}, ...extra,
})
