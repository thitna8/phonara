import { describe, expect, it, vi } from 'vitest'
import * as api from './api.js'
import { audioResponse, jsonResponse, mockFetch } from './test/helpers.js'

describe('error handling', () => {
  it('explains when the backend cannot be reached', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(api.getHealth()).rejects.toThrow('Cannot reach the backend')
  })

  it('shows the detail text sent by the backend', async () => {
    mockFetch({ 'GET /health': () => jsonResponse({ detail: 'Unknown voice' }, 422) })
    await expect(api.getHealth()).rejects.toThrow('Unknown voice')
  })

  it('joins validation messages when detail is a list', async () => {
    mockFetch({ 'GET /health': () => jsonResponse({ detail: [{ msg: 'too short' }, { msg: 'too long' }] }, 422) })
    await expect(api.getHealth()).rejects.toThrow('too short; too long')
  })

  it('stringifies other detail shapes', async () => {
    mockFetch({ 'GET /health': () => jsonResponse({ detail: { code: 7 } }, 400) })
    await expect(api.getHealth()).rejects.toThrow('{"code":7}')
  })

  it('falls back to the HTTP status when the body is not JSON', async () => {
    mockFetch({ 'GET /health': () => new Response('<html>oops</html>', { status: 500, statusText: 'Server Error' }) })
    await expect(api.getHealth()).rejects.toThrow('500 Server Error')
  })
})

describe('reading data', () => {
  it('fetches health and voices', async () => {
    const f = mockFetch({ 'GET /health': { status: 'ok' }, 'GET /voices': [{ id: 'a' }] })
    expect(await api.getHealth()).toEqual({ status: 'ok' })
    expect(await api.getVoices()).toEqual([{ id: 'a' }])
    expect(f.calls.map((c) => c.path)).toEqual(['/health', '/voices'])
  })

  it('builds encoded audio links for jobs', () => {
    expect(api.cloneJobAudioUrl('abc')).toBe('/clone/jobs/abc/audio')
    expect(api.cloneJobAudioUrl('a b/c')).toBe('/clone/jobs/a%20b%2Fc/audio')
  })
})

describe('synthesize', () => {
  it('posts the request and returns a playable result', async () => {
    const f = mockFetch({
      'POST /tts': () => audioResponse({ filename: 'tts_1.wav', audioSeconds: 2.5, generationSeconds: 0.8 }),
    })
    const result = await api.synthesize({ text: 'Hi', voice: 'af_heart', speed: 1.1 })
    expect(result).toMatchObject({ filename: 'tts_1.wav', audioSeconds: 2.5, generationSeconds: 0.8 })
    expect(result.url).toMatch(/^blob:/)
    const [{ options }] = f.requests('POST', '/tts')
    expect(options.headers['Content-Type']).toBe('application/json')
    expect(JSON.parse(options.body)).toEqual({ text: 'Hi', voice: 'af_heart', speed: 1.1 })
  })

  it('uses a default file name when the header is missing', async () => {
    mockFetch({ 'POST /tts': () => new Response('RIFFfake', { status: 200 }) })
    const result = await api.synthesize({ text: 'Hi', voice: 'af_heart', speed: 1 })
    expect(result.filename).toBe('speech.wav')
  })
})

describe('cloned voices', () => {
  it('uploads a voice as multipart form data', async () => {
    const f = mockFetch({ 'POST /clone/voices': () => jsonResponse({ id: 'anna-1' }, 201) })
    const file = new File(['abc'], 'ref.wav', { type: 'audio/wav' })
    const voice = await api.addClonedVoice({ name: 'Anna', refText: 'Hello there', file })
    expect(voice).toEqual({ id: 'anna-1' })
    const body = f.requests('POST', '/clone/voices')[0].options.body
    expect(body).toBeInstanceOf(FormData)
    expect(body.get('name')).toBe('Anna')
    expect(body.get('ref_text')).toBe('Hello there')
    expect(body.get('audio').name).toBe('ref.wav')
  })

  it('deletes a voice using an encoded id', async () => {
    const f = mockFetch({ 'DELETE /clone/voices/a%2Fb': { deleted: 'a/b' } })
    expect(await api.deleteClonedVoice('a/b')).toEqual({ deleted: 'a/b' })
    expect(f.calls[0].method).toBe('DELETE')
  })

  it('starts a clone job with a JSON payload and lists jobs', async () => {
    const f = mockFetch({ 'POST /clone/jobs': () => jsonResponse({ id: 'j1' }, 202), 'GET /clone/jobs': [{ id: 'j1' }] })
    const payload = { voice_id: 'v', text: 'Hi', nfe_step: 8, cfg_strength: 0, speed: 1 }
    expect(await api.startCloneJob(payload)).toEqual({ id: 'j1' })
    expect(JSON.parse(f.requests('POST', '/clone/jobs')[0].options.body)).toEqual(payload)
    expect(await api.getCloneJobs()).toEqual([{ id: 'j1' }])
  })
})

describe('delivery styles', () => {
  it('reads the style catalogue', async () => {
    mockFetch({ 'GET /delivery': { engines: {} } })
    expect(await api.getDelivery()).toEqual({ engines: {} })
  })

  it('asks the backend to check a script and returns its verdict as is', async () => {
    const f = mockFetch({ 'POST /script/parse': { ok: false, error: { message: 'bad (line 2)', position: 4, line: 2 } } })
    const r = await api.parseScript({ script: '[x]', styles: ['sad'], intensity: 0.5 })
    expect(r.ok).toBe(false)
    expect(JSON.parse(f.requests('POST', '/script/parse')[0].options.body)).toEqual({
      script: '[x]', styles: ['sad'], intensity: 0.5, engine: 'kokoro',
    })
  })

  it('narrates a script and returns the audio like a plain request does', async () => {
    const f = mockFetch({ 'POST /narrate': () => audioResponse({ filename: 'narration_1.wav', audioSeconds: 7 }) })
    const r = await api.narrate({ script: '[sad]Hi[/]', voice: 'am_adam', pace: 1.2 })
    expect(r).toMatchObject({ filename: 'narration_1.wav', audioSeconds: 7 })
    expect(r.url).toMatch(/^blob:/)
    expect(JSON.parse(f.requests('POST', '/narrate')[0].options.body)).toEqual({
      script: '[sad]Hi[/]', voice: 'am_adam', styles: [], intensity: 1, pace: 1.2,
    })
  })

  it('shows the backend message when narrating fails', async () => {
    mockFetch({ 'POST /narrate': () => jsonResponse({ detail: 'Unknown style' }, 422) })
    await expect(api.narrate({ script: 'x', voice: 'v' })).rejects.toThrow('Unknown style')
  })
})
