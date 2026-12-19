// Thin wrapper around the Phonara backend. All paths are relative (Vite proxies them in development).

function describeError(detail, fallback) {
  if (!detail) return fallback
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map((d) => d.msg || JSON.stringify(d)).join('; ')
  return JSON.stringify(detail)
}

async function request(path, options) {
  let response
  try {
    response = await fetch(path, options)
  } catch {
    throw new Error('Cannot reach the backend. Is the server running on port 8000?')
  }
  if (!response.ok) {
    let detail
    try {
      detail = (await response.json()).detail
    } catch {
      /* not JSON */
    }
    throw new Error(describeError(detail, `${response.status} ${response.statusText}`))
  }
  return response
}

const json = async (path, options) => (await request(path, options)).json()

export const getHealth = () => json('/health')
export const getVoices = () => json('/voices')

export async function synthesize({ text, voice, speed }) {
  const response = await request('/tts', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, voice, speed }),
  })
  const blob = await response.blob()
  const disposition = response.headers.get('Content-Disposition') || ''
  const match = disposition.match(/filename="([^"]+)"/)
  return {
    url: URL.createObjectURL(blob),
    filename: match ? match[1] : 'speech.wav',
    audioSeconds: Number(response.headers.get('X-Audio-Seconds')),
    generationSeconds: Number(response.headers.get('X-Generation-Seconds')),
  }
}

export const getClonedVoices = () => json('/clone/voices')

export function addClonedVoice({ name, refText, file }) {
  const form = new FormData()
  form.append('name', name)
  form.append('ref_text', refText)
  form.append('audio', file)
  return json('/clone/voices', { method: 'POST', body: form })
}

export const deleteClonedVoice = (id) => json(`/clone/voices/${encodeURIComponent(id)}`, { method: 'DELETE' })

export const startCloneJob = (payload) =>
  json('/clone/jobs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })

export const getCloneJobs = () => json('/clone/jobs')
export const cloneJobAudioUrl = (id) => `/clone/jobs/${encodeURIComponent(id)}/audio`
