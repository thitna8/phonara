import { describe, expect, it } from 'vitest'
import { buildTag, hasTags, plainText, restyle, toStringOffset } from './markup.js'

const pick = (text, word) => [text.indexOf(word), text.indexOf(word) + word.length]
const run = (text, word, tag) => restyle(text, ...pick(text, word), tag)

describe('buildTag', () => {
  it('joins styles and leaves out default options', () => {
    expect(buildTag(['deep-mysterious'])).toBe('[deep-mysterious]')
    expect(buildTag(['deep-mysterious', 'slow-deliberate'], 100, 100)).toBe('[deep-mysterious+slow-deliberate]')
  })

  it('adds intensity and pace when they are not 100', () => {
    expect(buildTag(['sad'], 70, 100)).toBe('[sad intensity=70]')
    expect(buildTag(['sad'], 100, 90)).toBe('[sad pace=90]')
    expect(buildTag(['sad'], 70, 90)).toBe('[sad intensity=70 pace=90]')
    expect(buildTag(['sad'], 0, 50)).toBe('[sad intensity=0 pace=50]')
  })
})

describe('reading tags', () => {
  it('finds opening and closing tags', () => {
    expect(hasTags('plain text')).toBe(false)
    expect(hasTags('[sad]x[/]')).toBe(true)
    expect(hasTags('x[/]')).toBe(true)
  })

  it('leaves brackets that are not tags alone', () => {
    expect(hasTags('see [1] and [Note] and \\[sad]')).toBe(false)
    expect(plainText('see [1] and [Note]')).toBe('see [1] and [Note]')
  })

  it('removes tags and unescapes brackets for display', () => {
    expect(plainText('[sad intensity=50]Hello[/] there \\[x]')).toBe('Hello there [x]')
  })
})

describe('restyle', () => {
  it('wraps plain text and returns the new selection', () => {
    const text = 'Nobody saw it coming. The truth was hidden.'
    const r = run(text, 'The truth', '[low-ominous]')
    expect(r.text).toBe('Nobody saw it coming. [low-ominous]The truth[/] was hidden.')
    expect(r.text.slice(r.start, r.end)).toBe('The truth')
  })

  it('keeps leading and trailing spaces outside the tag', () => {
    const r = restyle('one two three', 3, 8, '[x]')
    expect(r.text).toBe('one [x]two[/] three')
  })

  it('asks for a selection when there is none or only spaces', () => {
    expect(restyle('one two', 2, 2, '[x]').error).toMatch(/Select some text/)
    expect(restyle('one   two', 3, 6, '[x]').error).toMatch(/Select some text/)
  })

  it('works whichever way the selection was made', () => {
    expect(restyle('one two', 7, 4, '[x]').text).toBe('one [x]two[/]')
  })

  it('splits a styled section when only part of it is restyled', () => {
    const r = run('[sad]one two three[/]', 'two', '[excited]')
    expect(r.text).toBe('[sad]one [/][excited]two[/][sad] three[/]')
    expect(r.text.slice(r.start, r.end)).toBe('two')
  })

  it('replaces the style of a section that is selected whole', () => {
    expect(run('[sad]one two[/]', 'one two', '[excited]').text).toBe('[excited]one two[/]')
  })

  it('merges a selection that spans several sections', () => {
    const text = '[a]one two[/] and [b]three four[/]'
    const r = restyle(text, text.indexOf('two'), text.indexOf('three') + 5, '[x]')
    expect(r.text).toBe('[a]one [/][x]two and three[/][b] four[/]')
  })

  it('leaves untouched sections as they were', () => {
    const r = run('Intro.\n\n[a]body[/]\n\nEnd.', 'End.', '[x]')
    expect(r.text).toBe('Intro.\n\n[a]body[/]\n\n[x]End.[/]')
  })

  it('snaps a selection that cuts through a tag', () => {
    const text = '[a]hello[/] world'
    expect(restyle(text, 1, text.length, '[x]').text).toBe('[x]hello world[/]')
    expect(restyle(text, 3, 9, '[x]').text).toBe('[x]hello[/] world')
  })

  it('never cuts an escaped bracket in two', () => {
    const text = 'say \\[hi] now'
    expect(restyle(text, 5, text.length, '[x]').text).toBe('say [x]\\[hi] now[/]')
    expect(restyle(text, 0, 5, '[x]').text).toBe('[x]say \\[[/]hi] now')
  })

  it('removes the styling from the selected part only when the tag is null', () => {
    const r = run('[a]one two[/]', 'two', null)
    expect(r.text).toBe('[a]one [/]two')
    expect(r.text.slice(r.start, r.end)).toBe('two')
  })

  it('clears a whole section', () => {
    expect(run('x [a]one two[/] y', 'one two', null).text).toBe('x one two y')
  })

  it('does not touch escaped brackets', () => {
    expect(restyle('say \\[hi] now', 0, 13, '[x]').text).toBe('[x]say \\[hi] now[/]')
  })

  it('refuses to guess when the tags are broken', () => {
    for (const bad of ['[a]never closed', 'stray [/] close', '[a]x[b]y[/][/]']) {
      expect(restyle(bad, 0, bad.length, '[x]').error).toMatch(/Fix the tag problem/)
    }
  })
})

describe('toStringOffset', () => {
  it('counts code points like the backend does', () => {
    expect(toStringOffset('plain', 3)).toBe(3)
    expect(toStringOffset('😀 hi', 2)).toBe(3)
    expect(toStringOffset('😀 hi', 99)).toBe(5)
  })
})
