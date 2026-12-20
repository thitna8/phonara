import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import AddVoice from './AddVoice.jsx'
import { jsonResponse, mockFetch } from '../test/helpers.js'

/** jsdom cannot decode audio, so fake the element that reads a clip's length. */
function stubAudio(duration) {
  class FakeAudio {
    set src(_url) {
      queueMicrotask(() => {
        if (duration === null) this.onerror?.()
        else {
          this.duration = duration
          this.onloadedmetadata?.()
        }
      })
    }
  }
  vi.stubGlobal('Audio', FakeAudio)
}

const clip = () => new File(['audio'], 'ref.wav', { type: 'audio/wav' })
const saveButton = () => screen.getByRole('button', { name: /Save voice|Saving/ })

async function fillIn(user, { name = 'Anna', text = 'Hello there friend', file = clip(), consent = true } = {}) {
  if (name) await user.type(screen.getByPlaceholderText('e.g. My voice'), name)
  if (text) await user.type(screen.getByPlaceholderText(/exact words spoken/), text)
  if (file) await user.upload(screen.getByLabelText(/Reference recording/), file)
  if (consent) await user.click(screen.getByRole('checkbox', { name: /permission to clone/ }))
}

describe('form validation', () => {
  it('starts disabled', () => {
    render(<AddVoice online onAdded={() => {}} />)
    expect(saveButton()).toBeDisabled()
  })

  it('enables saving once name, words and a good clip are provided', async () => {
    stubAudio(5)
    const user = userEvent.setup()
    render(<AddVoice online onAdded={() => {}} />)
    await fillIn(user)
    expect(await screen.findByText('Clip length: 5.0 s ✓')).toBeInTheDocument()
    expect(saveButton()).toBeEnabled()
  })

  it('needs the consent box ticked', async () => {
    stubAudio(5)
    const user = userEvent.setup()
    render(<AddVoice online onAdded={() => {}} />)
    await fillIn(user, { consent: false })
    await screen.findByText(/Clip length/)
    expect(saveButton()).toBeDisabled()
    await user.click(screen.getByRole('checkbox', { name: /permission to clone/ }))
    expect(saveButton()).toBeEnabled()
  })

  it.each([
    ['too short', 1, 'This clip is 1.0 s. Use 2 to 12 seconds.'],
    ['too long', 15, 'This clip is 15.0 s. Use 2 to 12 seconds.'],
  ])('rejects a clip that is %s', async (_label, seconds, message) => {
    stubAudio(seconds)
    const user = userEvent.setup()
    render(<AddVoice online onAdded={() => {}} />)
    await fillIn(user)
    expect(await screen.findByText(message)).toHaveClass('warn')
    expect(saveButton()).toBeDisabled()
  })

  it('lets the server judge a clip the browser cannot measure', async () => {
    stubAudio(null)
    const user = userEvent.setup()
    render(<AddVoice online onAdded={() => {}} />)
    await fillIn(user)
    expect(saveButton()).toBeEnabled()
  })

  it('needs at least three characters of transcript', async () => {
    stubAudio(5)
    const user = userEvent.setup()
    render(<AddVoice online onAdded={() => {}} />)
    await fillIn(user, { text: 'hi' })
    await screen.findByText(/Clip length/)
    expect(saveButton()).toBeDisabled()
  })

  it('stays disabled while the backend is offline', async () => {
    stubAudio(5)
    const user = userEvent.setup()
    render(<AddVoice online={false} onAdded={() => {}} />)
    await fillIn(user)
    await screen.findByText(/Clip length/)
    expect(saveButton()).toBeDisabled()
  })
})

describe('saving', () => {
  it('uploads the voice, reports it and clears the form', async () => {
    stubAudio(5)
    const saved = { id: 'anna-1', name: 'Anna' }
    const f = mockFetch({ 'POST /clone/voices': () => jsonResponse(saved, 201) })
    const onAdded = vi.fn()
    const user = userEvent.setup()
    render(<AddVoice online onAdded={onAdded} />)
    await fillIn(user, { name: '  Anna  ', text: '  Hello there friend  ' })
    await screen.findByText(/Clip length/)

    await user.click(saveButton())

    expect(await screen.findByText('Saved “Anna”.')).toBeInTheDocument()
    const body = f.requests('POST', '/clone/voices')[0].options.body
    expect(body.get('name')).toBe('Anna')
    expect(body.get('ref_text')).toBe('Hello there friend')
    expect(body.get('audio').name).toBe('ref.wav')
    expect(onAdded).toHaveBeenCalledWith(saved)
    expect(screen.getByPlaceholderText('e.g. My voice')).toHaveValue('')
    expect(screen.getByPlaceholderText(/exact words spoken/)).toHaveValue('')
    expect(saveButton()).toBeDisabled()
    expect(screen.getByRole('checkbox', { name: /permission to clone/ })).not.toBeChecked() // each voice needs its own consent
  })

  it('shows the server error and keeps the form filled in', async () => {
    stubAudio(5)
    mockFetch({ 'POST /clone/voices': () => jsonResponse({ detail: 'Could not read this audio file.' }, 422) })
    const onAdded = vi.fn()
    const user = userEvent.setup()
    render(<AddVoice online onAdded={onAdded} />)
    await fillIn(user)
    await screen.findByText(/Clip length/)
    await user.click(saveButton())
    expect(await screen.findByRole('alert')).toHaveTextContent('Could not read this audio file.')
    expect(onAdded).not.toHaveBeenCalled()
    expect(screen.getByPlaceholderText('e.g. My voice')).toHaveValue('Anna')
  })
})
