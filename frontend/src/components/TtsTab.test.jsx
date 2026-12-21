import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import TtsTab from './TtsTab.jsx'
import { DELIVERY, VOICES, audioResponse, jsonResponse, mockFetch, parsed, section } from '../test/helpers.js'

const ready = (extra = {}) =>
  mockFetch({
    'GET /voices': VOICES,
    'GET /delivery': DELIVERY,
    'POST /script/parse': parsed([]),
    'POST /tts': () => audioResponse({ filename: 'tts_test.wav' }),
    'POST /narrate': () => audioResponse({ filename: 'narration_test.wav', audioSeconds: 9.5 }),
    ...extra,
  })

async function renderReady(props = {}) {
  render(<TtsTab online maxChars={100} {...props} />)
  await screen.findByRole('option', { name: 'Emma (UK female)' })
}

const generateButton = () => screen.getByRole('button', { name: /Generate speech|Generating/ })

describe('voices', () => {
  it('groups the voices by accent', async () => {
    ready()
    await renderReady()
    expect(screen.getByRole('group', { name: 'American English' })).toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'British English' })).toBeInTheDocument()
    expect(screen.getAllByRole('option')).toHaveLength(3)
  })

  it('waits for the backend before loading anything', () => {
    const f = ready()
    render(<TtsTab online={false} maxChars={100} />)
    expect(f.calls).toHaveLength(0)
    expect(generateButton()).toBeDisabled()
    expect(screen.getByText('Waiting for the backend…')).toBeInTheDocument()
  })
})

describe('generating speech', () => {
  it('sends the text, voice and speed and shows the result', async () => {
    const f = ready()
    const user = userEvent.setup()
    await renderReady()
    await user.selectOptions(screen.getByRole('combobox'), 'am_adam')
    fireEvent.change(screen.getByRole('slider', { name: 'Speed' }), { target: { value: '1.5' } })
    expect(screen.getByText('Speed: 1.50×')).toBeInTheDocument()

    await user.click(generateButton())

    expect(await screen.findByText('3.2 s of audio, made in 1.5 s')).toBeInTheDocument()
    const body = JSON.parse(f.requests('POST', '/tts')[0].options.body)
    expect(body).toEqual({
      text: 'Hello! This is Phonara, speaking from your own computer.',
      voice: 'am_adam',
      speed: 1.5,
    })
    expect(screen.getByText('Adam (US male)', { selector: 'strong' })).toBeInTheDocument()
    const link = screen.getByRole('link', { name: 'Download WAV' })
    expect(link).toHaveAttribute('download', 'tts_test.wav')
    expect(link.getAttribute('href')).toMatch(/^blob:/)
  })

  it('trims the text before sending it', async () => {
    const f = ready()
    const user = userEvent.setup()
    await renderReady()
    fireEvent.change(screen.getByPlaceholderText(/Type or paste/), { target: { value: '  Hi there  ' } })
    await user.click(generateButton())
    await screen.findByText(/made in/)
    expect(JSON.parse(f.requests('POST', '/tts')[0].options.body).text).toBe('Hi there')
  })

  it('shows a busy state while the request runs', async () => {
    let finish
    ready({ 'POST /tts': () => new Promise((resolve) => { finish = () => resolve(audioResponse()) }) })
    const user = userEvent.setup()
    await renderReady()
    await user.click(generateButton())
    expect(screen.getByRole('button', { name: 'Generating…' })).toBeDisabled()
    finish()
    expect(await screen.findByRole('button', { name: 'Generate speech' })).toBeEnabled()
  })

  it('shows the backend error message', async () => {
    ready({ 'POST /tts': () => jsonResponse({ detail: 'Unknown voice' }, 422) })
    const user = userEvent.setup()
    await renderReady()
    await user.click(generateButton())
    expect(await screen.findByRole('alert')).toHaveTextContent('Unknown voice')
    expect(screen.queryByText('Results')).not.toBeInTheDocument()
  })

  it('keeps only the five newest results and frees the old audio', async () => {
    ready()
    const user = userEvent.setup()
    await renderReady()
    for (let i = 1; i <= 6; i++) {
      await user.click(generateButton())
      await waitFor(() => expect(screen.getAllByRole('link', { name: 'Download WAV' })).toHaveLength(Math.min(i, 5)))
      await waitFor(() => expect(generateButton()).toBeEnabled())
    }
    expect(URL.revokeObjectURL).toHaveBeenCalledTimes(1)
    expect(URL.revokeObjectURL).toHaveBeenCalledWith(URL.createObjectURL.mock.results[0].value)
  })
})

describe('text limits', () => {
  it('blocks generation for empty or whitespace-only text', async () => {
    ready()
    await renderReady()
    fireEvent.change(screen.getByPlaceholderText(/Type or paste/), { target: { value: '   ' } })
    expect(generateButton()).toBeDisabled()
  })

  it('warns and blocks when the text is over the limit', async () => {
    ready()
    await renderReady({ maxChars: 100 })
    fireEvent.change(screen.getByPlaceholderText(/Type or paste/), { target: { value: 'a'.repeat(101) } })
    expect(generateButton()).toBeDisabled()
    expect(screen.getByText('101 / 100 characters')).toHaveClass('warn')
    fireEvent.change(screen.getByPlaceholderText(/Type or paste/), { target: { value: 'a'.repeat(100) } })
    expect(generateButton()).toBeEnabled()
    expect(screen.getByText('100 / 100 characters')).toHaveClass('muted')
  })
})

describe('delivery styles', () => {
  const text = () => screen.getByPlaceholderText(/Type or paste/)

  async function styleWord(user, word, styleName) {
    await user.click(await screen.findByRole('button', { name: styleName }))
    const el = text()
    const start = el.value.indexOf(word)
    el.focus()
    el.setSelectionRange(start, start + word.length)
    fireEvent.keyUp(el)
    await user.click(screen.getByRole('button', { name: 'Apply to selection' }))
  }

  it('keeps using the plain endpoint when no style is chosen', async () => {
    const f = ready()
    const user = userEvent.setup()
    await renderReady()
    await user.click(generateButton())
    await screen.findByText(/made in/)
    expect(f.requests('POST', '/tts')).toHaveLength(1)
    expect(f.requests('POST', '/narrate')).toHaveLength(0)
  })

  it('sends a script with styled parts to /narrate', async () => {
    const f = ready()
    const user = userEvent.setup()
    await renderReady({ maxChars: 500 })
    await styleWord(user, 'This is Phonara', 'Whispering')
    expect(text()).toHaveValue('Hello! [whispering]This is Phonara[/], speaking from your own computer.')

    await user.click(generateButton())

    expect(await screen.findByText('9.5 s of audio, made in 1.5 s')).toBeInTheDocument()
    expect(f.requests('POST', '/tts')).toHaveLength(0)
    expect(JSON.parse(f.requests('POST', '/narrate')[0].options.body)).toEqual({
      script: 'Hello! [whispering]This is Phonara[/], speaking from your own computer.',
      voice: 'af_heart',
      styles: [],
      intensity: 1,
      pace: 1,
    })
    expect(screen.getByRole('link', { name: 'Download WAV' })).toHaveAttribute('download', 'narration_test.wav')
    expect(screen.getByText('Hello! This is Phonara, speaking from your own computer.')).toBeInTheDocument()
  })

  it('sends the whole-script style and the speed as the pace of unstyled text', async () => {
    const f = ready({ 'POST /script/parse': parsed([section(0, 57, 'x', ['deep-mysterious'])]) })
    const user = userEvent.setup()
    await renderReady({ maxChars: 500 })
    await user.click(await screen.findByRole('button', { name: 'Deep & Mysterious' }))
    fireEvent.change(screen.getByRole('slider', { name: 'Intensity' }), { target: { value: '80' } })
    await user.click(screen.getByRole('button', { name: 'Use for whole script' }))
    fireEvent.change(screen.getByRole('slider', { name: 'Speed' }), { target: { value: '0.9' } })
    expect(screen.getByText(/For text without a style of its own\./)).toBeInTheDocument()

    await user.click(generateButton())
    await screen.findByText(/made in/)

    expect(JSON.parse(f.requests('POST', '/narrate')[0].options.body)).toMatchObject({
      styles: ['deep-mysterious'],
      intensity: 0.8,
      pace: 0.9,
    })
  })

  it('caps the speed at 1.5 for a styled script and says so', async () => {
    const f = ready()
    const user = userEvent.setup()
    await renderReady()
    await user.click(await screen.findByRole('button', { name: 'Whispering' }))
    await user.click(screen.getByRole('button', { name: 'Use for whole script' }))
    fireEvent.change(screen.getByRole('slider', { name: 'Speed' }), { target: { value: '2' } })
    expect(screen.getByText(/limited to 1\.5× in a styled script/)).toBeInTheDocument()
    await user.click(generateButton())
    await screen.findByText(/made in/)
    expect(JSON.parse(f.requests('POST', '/narrate')[0].options.body).pace).toBe(1.5)
  })

  it('returns to the plain endpoint when the whole-script style is cleared', async () => {
    const f = ready()
    const user = userEvent.setup()
    await renderReady()
    await user.click(await screen.findByRole('button', { name: 'Whispering' }))
    await user.click(screen.getByRole('button', { name: 'Use for whole script' }))
    await user.click(screen.getByRole('button', { name: 'Clear' }))
    await user.click(generateButton())
    await screen.findByText(/made in/)
    expect(f.requests('POST', '/tts')).toHaveLength(1)
    expect(f.requests('POST', '/narrate')).toHaveLength(0)
  })

  it('blocks generation while the script has a tag problem', async () => {
    ready({ 'POST /script/parse': { ok: false, error: { message: 'This style is never closed (line 1)', position: 0, line: 1 } } })
    await renderReady()
    fireEvent.change(text(), { target: { value: '[sad]never closed' } })
    expect(await screen.findByRole('alert')).toHaveTextContent('never closed')
    await waitFor(() => expect(generateButton()).toBeDisabled())
    fireEvent.change(text(), { target: { value: '' } })
    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument())
  })

  it('shows the backend message when a styled render fails', async () => {
    ready({ 'POST /narrate': () => jsonResponse({ detail: 'Unknown style' }, 422) })
    const user = userEvent.setup()
    await renderReady()
    await user.click(await screen.findByRole('button', { name: 'Whispering' }))
    await user.click(screen.getByRole('button', { name: 'Use for whole script' }))
    await user.click(generateButton())
    expect(await screen.findByText('Unknown style')).toBeInTheDocument()
  })

  it('still works if the styles cannot be loaded', async () => {
    ready({ 'GET /delivery': () => jsonResponse({ detail: 'nope' }, 500) })
    const user = userEvent.setup()
    await renderReady()
    expect(screen.queryByRole('group', { name: 'Delivery styles' })).not.toBeInTheDocument()
    await user.click(generateButton())
    expect(await screen.findByText(/made in/)).toBeInTheDocument()
  })
})
