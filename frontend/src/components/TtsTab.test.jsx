import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import TtsTab from './TtsTab.jsx'
import { VOICES, audioResponse, jsonResponse, mockFetch } from '../test/helpers.js'

const ready = (extra = {}) =>
  mockFetch({ 'GET /voices': VOICES, 'POST /tts': () => audioResponse({ filename: 'tts_test.wav' }), ...extra })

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
    fireEvent.change(screen.getByRole('slider'), { target: { value: '1.5' } })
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
