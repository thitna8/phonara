import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import CloneTab from './CloneTab.jsx'
import { DELIVERY, jsonResponse, mockFetch, parsed } from '../test/helpers.js'

const ANNA = { id: 'anna-1a2b3c', name: 'Anna', ref_text: 'Hello there', duration: 3.4, created: '2026-01-02T10:00:00' }
const BEN = { id: 'ben-4d5e6f', name: 'Ben', ref_text: 'Good morning', duration: 5, created: '2026-01-01T10:00:00' }

const job = (overrides = {}) => ({
  id: 'job1',
  voice_id: ANNA.id,
  status: 'queued',
  chunks_done: 0,
  chunks_total: 0,
  text_chars: 20,
  elapsed_seconds: 0,
  queue_position: 1,
  audio_seconds: null,
  filename: null,
  error: null,
  ...overrides,
})

let voices
let jobs

/** A stateful fake backend: posting a job or deleting a voice changes what later GETs return. */
function backend(extra = {}) {
  return mockFetch({
    'GET /clone/voices': () => jsonResponse(voices),
    'GET /clone/jobs': () => jsonResponse(jobs),
    'GET /delivery': DELIVERY,
    'POST /script/parse': parsed([]),
    'POST /clone/jobs': ({ options }) => {
      const created = job({ id: `job${jobs.length + 1}`, voice_id: JSON.parse(options.body).voice_id })
      jobs = [created, ...jobs]
      return jsonResponse(created, 202)
    },
    [`DELETE /clone/voices/${ANNA.id}`]: () => {
      voices = voices.filter((v) => v.id !== ANNA.id)
      return jsonResponse({ deleted: ANNA.id })
    },
    ...extra,
  })
}

const generateButton = () => screen.getByRole('button', { name: /Generate in this voice|Starting/ })

beforeEach(() => {
  voices = [ANNA, BEN]
  jobs = []
})

describe('voice list', () => {
  it('explains what to do when there are no voices', async () => {
    voices = []
    backend()
    render(<CloneTab online maxChars={1000} />)
    expect(await screen.findByText('No cloned voices yet. Add one above.')).toBeInTheDocument()
    expect(screen.getByText('Add and select a voice first.')).toBeInTheDocument()
    expect(generateButton()).toBeDisabled()
  })

  it('lists the voices and selects the first one', async () => {
    backend()
    render(<CloneTab online maxChars={1000} />)
    expect(await screen.findByRole('radio', { name: /Anna/ })).toBeChecked()
    expect(screen.getByRole('radio', { name: /Ben/ })).not.toBeChecked()
    expect(screen.getByText('“Hello there”')).toBeInTheDocument()
    expect(generateButton()).toBeEnabled()
  })

  it('lets you pick another voice', async () => {
    const f = backend()
    const user = userEvent.setup()
    render(<CloneTab online maxChars={1000} />)
    await user.click(await screen.findByRole('radio', { name: /Ben/ }))
    expect(screen.getByRole('radio', { name: /Ben/ })).toBeChecked()
    await user.click(generateButton())
    await screen.findByText('Recent clones')
    expect(JSON.parse(f.requests('POST', '/clone/jobs')[0].options.body).voice_id).toBe(BEN.id)
  })

  it('does nothing while the backend is offline', () => {
    const f = backend()
    render(<CloneTab online={false} maxChars={1000} />)
    expect(f.calls).toHaveLength(0)
    expect(generateButton()).toBeDisabled()
  })
})

describe('deleting a voice', () => {
  it('asks for confirmation and can be cancelled', async () => {
    const f = backend()
    const user = userEvent.setup()
    render(<CloneTab online maxChars={1000} />)
    await screen.findByText('Anna')
    await user.click(screen.getAllByRole('button', { name: 'Delete' })[0])
    expect(screen.getByText(/Delete this voice\?/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByText(/Delete this voice\?/)).not.toBeInTheDocument()
    expect(f.calls.some((c) => c.method === 'DELETE')).toBe(false)
  })

  it('deletes after confirmation and refreshes the list', async () => {
    const f = backend()
    const user = userEvent.setup()
    render(<CloneTab online maxChars={1000} />)
    await screen.findByText('Anna')
    await user.click(screen.getAllByRole('button', { name: 'Delete' })[0])
    await user.click(screen.getByRole('button', { name: 'Yes, delete' }))
    await waitFor(() => expect(screen.queryByText('Anna')).not.toBeInTheDocument())
    expect(f.requests('DELETE', `/clone/voices/${ANNA.id}`)).toHaveLength(1)
    expect(screen.getByRole('radio', { name: /Ben/ })).toBeChecked()
  })

  it('shows an error when the delete fails', async () => {
    backend({ [`DELETE /clone/voices/${ANNA.id}`]: () => jsonResponse({ detail: 'Voice not found' }, 404) })
    const user = userEvent.setup()
    render(<CloneTab online maxChars={1000} />)
    await screen.findByText('Anna')
    await user.click(screen.getAllByRole('button', { name: 'Delete' })[0])
    await user.click(screen.getByRole('button', { name: 'Yes, delete' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Voice not found')
  })
})

describe('starting a clone', () => {
  it('sends the Fast preset by default', async () => {
    const f = backend()
    const user = userEvent.setup()
    render(<CloneTab online maxChars={1000} />)
    await screen.findByText('Anna')
    await user.click(generateButton())

    expect(await screen.findByText('Waiting in line (position 1).')).toBeInTheDocument()
    expect(JSON.parse(f.requests('POST', '/clone/jobs')[0].options.body)).toEqual({
      voice_id: ANNA.id,
      text: 'This is my cloned voice, generated on my own computer.',
      nfe_step: 8,
      cfg_strength: 0,
      speed: 1,
      styles: [],
      intensity: 1,
    })
  })

  it('sends the Best quality preset and the chosen speed', async () => {
    const f = backend()
    const user = userEvent.setup()
    render(<CloneTab online maxChars={1000} />)
    await screen.findByText('Anna')
    await user.selectOptions(screen.getByRole('combobox'), 'best')
    fireEvent.change(screen.getByRole('slider', { name: 'Speed' }), { target: { value: '0.8' } })
    await user.click(generateButton())
    await screen.findByText('Recent clones')
    const body = JSON.parse(f.requests('POST', '/clone/jobs')[0].options.body)
    expect(body).toMatchObject({ nfe_step: 16, cfg_strength: 2, speed: 0.8 })
  })

  it('remembers which voice and text a job used', async () => {
    backend()
    const user = userEvent.setup()
    render(<CloneTab online maxChars={1000} />)
    await screen.findByText('Anna')
    await user.click(generateButton())
    await screen.findByText('Recent clones')
    const saved = JSON.parse(localStorage.getItem('phonara.cloneJobMeta'))
    expect(saved.job1).toEqual({ voiceName: 'Anna', snippet: 'This is my cloned voice, generated on my own computer.' })
  })

  it('shows the backend error if the job cannot start', async () => {
    backend({ 'POST /clone/jobs': () => jsonResponse({ detail: "Unknown voice 'x'" }, 404) })
    const user = userEvent.setup()
    render(<CloneTab online maxChars={1000} />)
    await screen.findByText('Anna')
    await user.click(generateButton())
    expect(await screen.findByRole('alert')).toHaveTextContent("Unknown voice 'x'")
    expect(screen.queryByText('Recent clones')).not.toBeInTheDocument()
  })

  it('blocks text that is empty or over the limit', async () => {
    backend()
    render(<CloneTab online maxChars={20} />)
    await screen.findByText('Anna')
    const box = screen.getByRole('textbox', { name: /Text/ })
    expect(generateButton()).toBeDisabled() // the default sentence is longer than 20 characters
    fireEvent.change(box, { target: { value: 'Short text' } })
    expect(generateButton()).toBeEnabled()
    fireEvent.change(box, { target: { value: '   ' } })
    expect(generateButton()).toBeDisabled()
  })
})

describe('job cards', () => {
  it('shows progress for a running job', async () => {
    jobs = [job({ status: 'running', chunks_done: 1, chunks_total: 3, elapsed_seconds: 12.4 })]
    backend()
    render(<CloneTab online maxChars={1000} />)
    expect(await screen.findByText(/Working… 12 s elapsed · part 2 of 3/)).toBeInTheDocument()
    expect(screen.getByLabelText('progress').firstChild).toHaveStyle({ width: '33%' })
    expect(screen.getByText('running')).toHaveClass('badge-running')
  })

  it('says the model is loading before the first chunk', async () => {
    jobs = [job({ status: 'running', elapsed_seconds: 3 })]
    backend()
    render(<CloneTab online maxChars={1000} />)
    expect(await screen.findByText(/loading the model/)).toBeInTheDocument()
    expect(screen.getByLabelText('progress').firstChild).toHaveStyle({ width: '4%' })
  })

  it('shows the queue position of a waiting job', async () => {
    jobs = [job({ status: 'queued', queue_position: 2 })]
    backend()
    render(<CloneTab online maxChars={1000} />)
    expect(await screen.findByText('Waiting in line (position 2).')).toBeInTheDocument()
  })

  it('shows the error of a failed job', async () => {
    jobs = [job({ status: 'error', error: 'RuntimeError: boom' })]
    backend()
    render(<CloneTab online maxChars={1000} />)
    expect(await screen.findByText('RuntimeError: boom')).toHaveClass('error')
  })

  it('offers playback and download for a finished job', async () => {
    jobs = [job({ status: 'done', audio_seconds: 4.26, elapsed_seconds: 31.2 })]
    backend()
    render(<CloneTab online maxChars={1000} />)
    expect(await screen.findByText('4.3 s of audio, made in 31 s')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Download WAV' })).toHaveAttribute('href', '/clone/jobs/job1/audio')
  })

  it('uses the saved voice name and snippet, with a fallback for unknown jobs', async () => {
    localStorage.setItem('phonara.cloneJobMeta', JSON.stringify({ job1: { voiceName: 'Anna', snippet: 'Hello world' } }))
    jobs = [job({ id: 'job1', status: 'done' }), job({ id: 'job2', status: 'done' })]
    backend()
    render(<CloneTab online maxChars={1000} />)
    expect(await screen.findByText('Hello world')).toBeInTheDocument()
    expect(screen.getByText('Anna', { selector: 'strong' })).toBeInTheDocument()
    expect(screen.getByText('Cloned voice')).toBeInTheDocument()
  })

  it('survives corrupted saved data', async () => {
    localStorage.setItem('phonara.cloneJobMeta', '{not json')
    jobs = [job({ status: 'done' })]
    backend()
    render(<CloneTab online maxChars={1000} />)
    expect(await screen.findByText('Cloned voice')).toBeInTheDocument()
  })

  it('shows only the eight most recent jobs', async () => {
    jobs = Array.from({ length: 10 }, (_, i) => job({ id: `j${i}`, status: 'done' }))
    backend()
    render(<CloneTab online maxChars={1000} />)
    await screen.findAllByRole('link', { name: 'Download WAV' })
    expect(screen.getAllByRole('link', { name: 'Download WAV' })).toHaveLength(8)
  })
})

describe('delivery styles', () => {
  const text = () => screen.getByPlaceholderText(/Type or paste/)

  async function ready() {
    const f = backend()
    const user = userEvent.setup()
    render(<CloneTab online maxChars={1000} />)
    await screen.findByText('Anna')
    return { f, user }
  }

  it('offers the styles of the cloning engine, not of the other one', async () => {
    DELIVERY.engines.f5.styles.push({ id: 'sad', name: 'Sad', blurb: 'Sad', conflicts: [], effect: {} })
    try {
      await ready()
      const group = await screen.findByRole('group', { name: 'Delivery styles' })
      expect(group).toHaveTextContent('WhisperingSad')
      expect(group).not.toHaveTextContent('Deep')
    } finally {
      DELIVERY.engines.f5.styles.pop()
    }
  })

  it('sends styled parts inside the text and the whole-script style with the job', async () => {
    const { f, user } = await ready()
    await user.click(await screen.findByRole('button', { name: 'Whispering' }))
    const el = text()
    const start = el.value.indexOf('my cloned voice')
    el.focus()
    el.setSelectionRange(start, start + 'my cloned voice'.length)
    fireEvent.keyUp(el)
    await user.click(screen.getByRole('button', { name: 'Apply to selection' }))
    await user.click(screen.getByRole('button', { name: 'Use for whole script' }))

    await user.click(generateButton())
    await screen.findByText('Waiting in line (position 1).')

    expect(JSON.parse(f.requests('POST', '/clone/jobs')[0].options.body)).toMatchObject({
      text: 'This is [whispering]my cloned voice[/], generated on my own computer.',
      styles: ['whispering'],
      intensity: 1,
    })
  })

  it('remembers the text without its tags as the label of the job', async () => {
    const { user } = await ready()
    fireEvent.change(text(), { target: { value: '[whispering]Quiet words[/] and loud ones' } })
    await user.click(generateButton())
    await screen.findByText('Waiting in line (position 1).')
    const saved = JSON.parse(localStorage.getItem('phonara.cloneJobMeta'))
    expect(saved.job1.snippet).toBe('Quiet words and loud ones')
  })

  it('blocks generating while the script has a tag problem', async () => {
    backend({ 'POST /script/parse': { ok: false, error: { message: 'This style is never closed (line 1)', position: 0, line: 1 } } })
    render(<CloneTab online maxChars={1000} />)
    await screen.findByText('Anna')
    fireEvent.change(text(), { target: { value: '[sad]oops' } })
    expect(await screen.findByRole('alert')).toHaveTextContent('never closed')
    await waitFor(() => expect(generateButton()).toBeDisabled())
  })
})
