// @vitest-environment jsdom
// Tests the style editor against the real index.html, so a renamed element breaks a test.
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createEditor } from './editor.js'

const html = readFileSync(join(process.cwd(), 'index.html'), 'utf8') // tests run from web-demo/
const body = html.slice(html.indexOf('<body>') + 6, html.indexOf('<script type="module"'))
const SCRIPT = 'Nobody saw it coming. The truth was hidden.'

let editor
let changed
const $ = (id) => document.getElementById(id)
const chip = (name) => [...document.querySelectorAll('.chip')].find((b) => b.textContent === name)
const sections = () => [...document.querySelectorAll('#sections .section')]

function setText(value) {
  $('text').value = value
  $('text').dispatchEvent(new Event('input', { bubbles: true }))
}
function highlight(word) {
  const text = $('text')
  const start = text.value.indexOf(word)
  text.focus()
  text.setSelectionRange(start, start + word.length)
  text.dispatchEvent(new Event('select', { bubbles: true }))
}
const setRange = (id, value) => {
  $(id).value = String(value)
  $(id).dispatchEvent(new Event('input', { bubbles: true }))
}

beforeEach(() => {
  document.body.innerHTML = body
  $('text').value = SCRIPT
  changed = vi.fn()
  editor = createEditor(
    {
      text: $('text'), chips: $('chips'), intensity: $('intensity'), intensityLabel: $('intensity-label'),
      pace: $('pace'), paceLabel: $('pace-label'), apply: $('apply'), useWhole: $('use-whole'),
      remove: $('remove'), note: $('style-note'), sections: $('sections'), wholeLine: $('whole-line'),
      wholeText: $('whole-text'), clearWhole: $('clear-whole'), problem: $('problem'),
    },
    changed,
  )
})

describe('the style buttons', () => {
  it('offers all 15 styles in order', () => {
    const names = [...document.querySelectorAll('.chip')].map((b) => b.textContent)
    expect(names).toHaveLength(15)
    expect(names.slice(0, 3)).toEqual(['Deep & Mysterious', 'Low & Ominous', 'Calm & Reflective'])
  })

  it('lets styles be combined and greys out the ones that clash', () => {
    chip('Low & Ominous').click()
    chip('Deep & Mysterious').click()
    expect(chip('Low & Ominous').getAttribute('aria-pressed')).toBe('true')
    expect(chip('Deep & Mysterious').getAttribute('aria-pressed')).toBe('true')
    expect(chip('Excited').disabled).toBe(true)
    expect(chip('Excited').title).toBe('Does not combine with Low & Ominous')
    chip('Low & Ominous').click()
    expect(chip('Excited').disabled).toBe(false)
  })

  it('needs both a selection and a style before applying', () => {
    expect($('apply').disabled).toBe(true)
    chip('Whispering').click()
    expect($('apply').disabled).toBe(true)
    highlight('The truth')
    expect($('apply').disabled).toBe(false)
    expect($('remove').disabled).toBe(false)
  })

  it('shows the intensity and pace values', () => {
    setRange('intensity', 70)
    setRange('pace', 90)
    expect($('intensity-label').textContent).toBe('Intensity: 70%')
    expect($('pace-label').textContent).toBe('Pace: 90%')
  })
})

describe('styling selected text', () => {
  it('wraps the selection in a tag and keeps it highlighted', () => {
    chip('Deep & Mysterious').click()
    chip('Whispering').click()
    highlight('The truth')
    $('apply').click()
    expect($('text').value).toBe('Nobody saw it coming. [deep-mysterious+whispering]The truth[/] was hidden.')
    expect($('text').value.slice($('text').selectionStart, $('text').selectionEnd)).toBe('The truth')
  })

  it('writes intensity and pace into the tag', () => {
    setRange('intensity', 70)
    setRange('pace', 90)
    chip('Whispering').click()
    highlight('hidden')
    $('apply').click()
    expect($('text').value).toContain('[whispering intensity=70 pace=90]hidden[/]')
  })

  it('removes a style from part of a section', () => {
    setText('[excited]one two three[/]')
    highlight('two')
    $('remove').click()
    expect($('text').value).toBe('[excited]one [/]two[excited] three[/]')
  })

  it('explains why a restyle was refused', () => {
    setText('[excited]never closed')
    chip('Whispering').click()
    highlight('never')
    $('apply').click()
    expect($('style-note').textContent).toMatch(/Fix the tag problem/)
    expect($('text').value).toBe('[excited]never closed')
  })
})

describe('the whole-script style', () => {
  it('is set, shown, used for text without a tag and cleared', () => {
    expect(editor.state().styled).toBe(false)
    setRange('intensity', 60)
    chip('Whispering').click()
    $('use-whole').click()
    expect($('whole-line').hidden).toBe(false)
    expect($('whole-text').textContent).toBe('Whispering · 60%')
    expect(editor.state()).toMatchObject({ styled: true, whole: { styles: ['whispering'], intensity: 0.6 } })
    expect(sections()[0].textContent).toContain('Whispering · 60%')

    $('clear-whole').click()
    expect($('whole-line').hidden).toBe(true)
    expect(editor.state().styled).toBe(false)
  })

  it('counts a script with tags as styled even without a whole-script style', () => {
    setText('Plain. [sad]Tagged.[/]')
    expect(editor.state().styled).toBe(true)
  })
})

describe('the sections strip and problems', () => {
  it('lists sections with their styles and options, and selects one when clicked', () => {
    setText('[whispering intensity=70 pace=90]Hello[/] there')
    expect(sections().map((s) => s.firstChild.textContent)).toEqual(['Whispering · 70% · pace 90%', 'Default'])
    expect(sections()[0].className).toBe('section tagged')
    expect(sections()[0].style.getPropertyValue('--hue')).not.toBe('')
    sections()[1].click()
    expect($('text').value.slice($('text').selectionStart, $('text').selectionEnd)).toBe(' there')
  })

  it('shows a tag problem with its line number and tells the page', () => {
    changed.mockClear()
    setText('fine\n[sad]never closed')
    expect($('problem').hidden).toBe(false)
    expect($('problem').textContent).toBe('This style is never closed. Add [/] where it should end (line 2)')
    expect(editor.state().problem).toContain('never closed')
    expect(sections()).toHaveLength(0)
    expect(changed).toHaveBeenCalled()
    setText('fine')
    expect($('problem').hidden).toBe(true)
    expect(editor.state().problem).toBe('')
  })

  it('shows nothing for an empty script', () => {
    setText('   ')
    expect($('sections').hidden).toBe(true)
    expect($('problem').hidden).toBe(true)
  })
})
