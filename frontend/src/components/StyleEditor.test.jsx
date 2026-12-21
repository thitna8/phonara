import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import StyleEditor from './StyleEditor.jsx'
import { DELIVERY, jsonResponse, mockFetch, parsed, section } from '../test/helpers.js'

const KOKORO = DELIVERY.engines.kokoro
const SCRIPT = 'Nobody saw it coming. The truth was hidden.'

function Harness({ initial = SCRIPT, catalog = KOKORO, onProblem }) {
  const [value, setValue] = useState(initial)
  const [whole, setWhole] = useState({ styles: [], intensity: 1 })
  return (
    <>
      <StyleEditor
        value={value}
        onChange={setValue}
        catalog={catalog}
        engine="kokoro"
        whole={whole}
        onWholeChange={setWhole}
        maxChars={500}
        onProblem={onProblem}
      />
      <div data-testid="script">{value}</div>
      <div data-testid="whole">{JSON.stringify(whole)}</div>
    </>
  )
}

const box = () => screen.getByPlaceholderText(/Type or paste/)
const script = () => screen.getByTestId('script').textContent
const chip = (name) => screen.getByRole('button', { name })

function highlight(word) {
  const el = box()
  const start = el.value.indexOf(word)
  el.focus()
  el.setSelectionRange(start, start + word.length)
  fireEvent.keyUp(el)
}

const okParse = (sections = []) => ({ 'POST /script/parse': parsed(sections) })

describe('before the styles are known', () => {
  it('shows only the text box', () => {
    mockFetch(okParse())
    render(<Harness catalog={null} />)
    expect(box()).toBeInTheDocument()
    expect(screen.queryByRole('group', { name: 'Delivery styles' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Apply to selection' })).not.toBeInTheDocument()
  })
})

describe('the style panel', () => {
  it('offers every style the engine supports', () => {
    mockFetch(okParse())
    render(<Harness />)
    const names = screen.getAllByRole('button', { pressed: false }).map((b) => b.textContent)
    expect(names).toEqual(['Deep & Mysterious', 'Low & Ominous', 'Excited', 'Whispering'])
  })

  it('hides the pace slider when the engine cannot change speed', () => {
    mockFetch(okParse())
    render(<Harness catalog={{ ...KOKORO, controls: ['gain_db'] }} />)
    expect(screen.getByRole('slider', { name: 'Intensity' })).toBeInTheDocument()
    expect(screen.queryByRole('slider', { name: 'Pace' })).not.toBeInTheDocument()
  })

  it('lets styles be combined and switches off the ones that clash', async () => {
    mockFetch(okParse())
    const user = userEvent.setup()
    render(<Harness />)
    await user.click(chip('Low & Ominous'))
    await user.click(chip('Deep & Mysterious'))
    expect(chip('Low & Ominous')).toHaveAttribute('aria-pressed', 'true')
    expect(chip('Deep & Mysterious')).toHaveAttribute('aria-pressed', 'true')
    expect(chip('Excited')).toBeDisabled()
    expect(chip('Excited')).toHaveAttribute('title', 'Does not combine with Low & Ominous')
    await user.click(chip('Low & Ominous'))
    expect(chip('Excited')).toBeEnabled()
  })

  it('needs both a selection and a style before applying', async () => {
    mockFetch(okParse())
    const user = userEvent.setup()
    render(<Harness />)
    const apply = screen.getByRole('button', { name: 'Apply to selection' })
    expect(apply).toBeDisabled()
    await user.click(chip('Whispering'))
    expect(apply).toBeDisabled()
    highlight('The truth')
    expect(apply).toBeEnabled()
  })
})

describe('styling selected text', () => {
  it('wraps the selection in a tag and keeps it highlighted', async () => {
    mockFetch(okParse())
    const user = userEvent.setup()
    render(<Harness />)
    await user.click(chip('Deep & Mysterious'))
    await user.click(chip('Whispering'))
    highlight('The truth')
    await user.click(screen.getByRole('button', { name: 'Apply to selection' }))
    expect(script()).toBe('Nobody saw it coming. [deep-mysterious+whispering]The truth[/] was hidden.')
    expect(box().value.slice(box().selectionStart, box().selectionEnd)).toBe('The truth')
  })

  it('writes intensity and pace into the tag', async () => {
    mockFetch(okParse())
    const user = userEvent.setup()
    render(<Harness />)
    fireEvent.change(screen.getByRole('slider', { name: 'Intensity' }), { target: { value: '70' } })
    fireEvent.change(screen.getByRole('slider', { name: 'Pace' }), { target: { value: '90' } })
    expect(screen.getByText('Intensity: 70%')).toBeInTheDocument()
    expect(screen.getByText('Pace: 90%')).toBeInTheDocument()
    await user.click(chip('Whispering'))
    highlight('hidden')
    await user.click(screen.getByRole('button', { name: 'Apply to selection' }))
    expect(script()).toBe('Nobody saw it coming. The truth was [whispering intensity=70 pace=90]hidden[/].')
  })

  it('leaves pace out of the tag when the engine cannot change it', async () => {
    mockFetch(okParse())
    const user = userEvent.setup()
    const { rerender } = render(<Harness />)
    fireEvent.change(screen.getByRole('slider', { name: 'Pace' }), { target: { value: '90' } })
    rerender(<Harness catalog={{ ...KOKORO, controls: ['gain_db'] }} />)
    expect(screen.queryByRole('slider', { name: 'Pace' })).not.toBeInTheDocument()
    await user.click(chip('Whispering'))
    highlight('hidden')
    await user.click(screen.getByRole('button', { name: 'Apply to selection' }))
    expect(script()).toContain('[whispering]hidden[/]')
  })

  it('gives different parts different styles', async () => {
    mockFetch(okParse())
    const user = userEvent.setup()
    render(<Harness />)
    await user.click(chip('Whispering'))
    highlight('Nobody')
    await user.click(screen.getByRole('button', { name: 'Apply to selection' }))
    await user.click(chip('Whispering'))
    await user.click(chip('Excited'))
    highlight('hidden')
    await user.click(screen.getByRole('button', { name: 'Apply to selection' }))
    expect(script()).toBe('[whispering]Nobody[/] saw it coming. The truth was [excited]hidden[/].')
  })

  it('removes the style from the selected part', async () => {
    mockFetch(okParse())
    const user = userEvent.setup()
    render(<Harness initial="[excited]one two three[/]" />)
    highlight('two')
    await user.click(screen.getByRole('button', { name: 'Remove style from selection' }))
    expect(script()).toBe('[excited]one [/]two[excited] three[/]')
  })

  it('explains why a restyle was refused when the tags are broken', async () => {
    mockFetch(okParse())
    const user = userEvent.setup()
    render(<Harness initial="[excited]never closed" />)
    await user.click(chip('Whispering'))
    highlight('never')
    await user.click(screen.getByRole('button', { name: 'Apply to selection' }))
    expect(screen.getByRole('status')).toHaveTextContent('Fix the tag problem')
    expect(script()).toBe('[excited]never closed')
  })
})

describe('whole-script style', () => {
  it('sets, shows and clears the style for text without its own tag', async () => {
    const f = mockFetch(okParse([section(0, 43, SCRIPT, ['whispering'])]))
    const user = userEvent.setup()
    render(<Harness />)
    fireEvent.change(screen.getByRole('slider', { name: 'Intensity' }), { target: { value: '60' } })
    await user.click(chip('Whispering'))
    await user.click(screen.getByRole('button', { name: 'Use for whole script' }))
    expect(screen.getByTestId('whole')).toHaveTextContent('{"styles":["whispering"],"intensity":0.6}')
    expect(screen.getByText('Whole script:')).toBeInTheDocument()
    expect(script()).toBe(SCRIPT)

    await vi.waitFor(() => {
      const body = JSON.parse(f.requests('POST', '/script/parse').at(-1).options.body)
      expect(body).toMatchObject({ styles: ['whispering'], intensity: 0.6, engine: 'kokoro' })
    })
    await user.click(screen.getByRole('button', { name: 'Clear' }))
    expect(screen.queryByText('Whole script:')).not.toBeInTheDocument()
    expect(screen.getByTestId('whole')).toHaveTextContent('{"styles":[],"intensity":1}')
  })
})

describe('the section strip', () => {

  it('lists the sections with their styles and options', async () => {
    mockFetch(okParse([section(0, 6, 'Hello', ['whispering'], { intensity: 0.7, pace: 0.9 }), section(6, 12, ' there')]))
    render(<Harness initial="[whispering intensity=70 pace=90]Hello[/] there" />)
    const strip = await screen.findByLabelText('Script sections')
    expect(strip).toHaveTextContent('Whispering · 70% · pace 90%Hello')
    expect(strip).toHaveTextContent('Defaultthere')
    expect(strip.querySelectorAll('.tagged')).toHaveLength(1)
  })

  it('selects a section in the text when it is clicked', async () => {
    mockFetch(okParse([section(0, 5, 'Nobody', ['sad']), section(22, 43, ' The truth was hidden.')]))
    const user = userEvent.setup()
    render(<Harness />)
    await user.click(await screen.findByRole('button', { name: /Default/ }))
    expect(box().selectionStart).toBe(22)
    expect(box().selectionEnd).toBe(43)
    expect(screen.getByRole('button', { name: 'Remove style from selection' })).toBeEnabled()
  })

  it('maps backend offsets (code points) to the text box (UTF-16)', async () => {
    mockFetch(okParse([section(2, 4, 'hi')]))
    const user = userEvent.setup()
    render(<Harness initial="😀 hi" />)
    await user.click(await screen.findByRole('button', { name: /Default/ }))
    expect([box().selectionStart, box().selectionEnd]).toEqual([3, 5])
  })

  it('asks nothing of the backend for an empty script', () => {
    const f = mockFetch(okParse())
    render(<Harness initial="   " />)
    return new Promise((resolve) => setTimeout(resolve, 500)).then(() => {
      expect(f.requests('POST', '/script/parse')).toHaveLength(0)
      expect(screen.queryByLabelText('Script sections')).not.toBeInTheDocument()
    })
  })

  it('shows the error and tells the parent about it', async () => {
    const onProblem = vi.fn()
    mockFetch({ 'POST /script/parse': { ok: false, error: { message: 'This style is never closed (line 2)', position: 3, line: 2 } } })
    render(<Harness initial="[sad]oops" onProblem={onProblem} />)
    expect(await screen.findByRole('alert')).toHaveTextContent('This style is never closed (line 2)')
    expect(onProblem).toHaveBeenLastCalledWith('This style is never closed (line 2)')
    expect(screen.queryByLabelText('Script sections')).not.toBeInTheDocument()
  })

  it('keeps working when the check cannot be made', async () => {
    mockFetch({ 'POST /script/parse': () => jsonResponse({ detail: 'boom' }, 500) })
    render(<Harness />)
    await new Promise((resolve) => setTimeout(resolve, 500))
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})
