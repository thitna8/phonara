import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import App from './App.jsx'
import { HEALTH, VOICES, mockFetch } from './test/helpers.js'

const routes = (health = HEALTH) => ({
  'GET /health': health,
  'GET /voices': VOICES,
  'GET /clone/voices': [],
  'GET /clone/jobs': [],
})

describe('backend status', () => {
  it('shows Connecting first, then Ready once the backend answers', async () => {
    mockFetch(routes())
    render(<App />)
    expect(screen.getByText('Connecting…')).toBeInTheDocument()
    expect(await screen.findByText('Ready')).toBeInTheDocument()
  })

  it('says the model is loading while the backend warms up', async () => {
    mockFetch(routes({ ...HEALTH, status: 'loading' }))
    render(<App />)
    expect(await screen.findByText('Loading the voice model…')).toBeInTheDocument()
  })

  it('shows how to start the server when the backend is offline', async () => {
    mockFetch({ ...routes(), 'GET /health': () => { throw new TypeError('Failed to fetch') } })
    render(<App />)
    expect(await screen.findByText(/Backend offline/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Generate speech' })).toBeDisabled()
  })

  it('passes the backend text limit to the editor', async () => {
    mockFetch(routes({ ...HEALTH, max_chars: 123 }))
    render(<App />)
    expect(await screen.findByText(/\/ 123 characters/)).toBeInTheDocument()
  })
})

describe('tabs', () => {
  it('starts on Text to Speech', async () => {
    mockFetch(routes())
    render(<App />)
    expect(screen.getByRole('heading', { name: 'Phonara' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Text to Speech' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('heading', { name: 'Text to Speech' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Voice Cloning' })).not.toBeInTheDocument()
    await screen.findByText('Ready')
  })

  it('switches to Voice Cloning and back', async () => {
    mockFetch(routes())
    const user = userEvent.setup()
    render(<App />)
    await user.click(screen.getByRole('tab', { name: 'Voice Cloning' }))
    expect(screen.getByRole('heading', { name: 'Voice Cloning' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Text to Speech' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('tab', { name: 'Text to Speech' }))
    expect(screen.getByRole('heading', { name: 'Text to Speech' })).toBeInTheDocument()
    await screen.findByText('Ready')
  })

  it('keeps what you typed when you switch tabs', async () => {
    mockFetch(routes())
    const user = userEvent.setup()
    render(<App />)
    const box = screen.getAllByPlaceholderText(/Type or paste/)[0]
    await user.clear(box)
    await user.type(box, 'My draft')
    await user.click(screen.getByRole('tab', { name: 'Voice Cloning' }))
    await user.click(screen.getByRole('tab', { name: 'Text to Speech' }))
    expect(screen.getAllByPlaceholderText(/Type or paste/)[0]).toHaveValue('My draft')
    await screen.findByText('Ready')
  })
})
