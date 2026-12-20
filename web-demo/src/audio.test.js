import { describe, expect, it } from 'vitest'
import { concatAudio, encodeWav, splitText } from './audio.js'

describe('splitText', () => {
  it('returns nothing for empty text', () => {
    expect(splitText('')).toEqual([])
    expect(splitText('   \n  ')).toEqual([])
  })

  it('keeps a short text as one chunk', () => {
    expect(splitText('Hello there. How are you?')).toEqual(['Hello there. How are you?'])
  })

  it('packs sentences up to the limit and never splits inside one', () => {
    const chunks = splitText('One two three. Four five six. Seven eight nine.', 30)
    expect(chunks).toEqual(['One two three. Four five six.', 'Seven eight nine.'])
  })

  it('cuts a very long sentence at a space', () => {
    const long = 'word '.repeat(100).trim() + '.'
    const chunks = splitText(long, 50)
    expect(chunks.length).toBeGreaterThan(1)
    expect(chunks.every((c) => c.length <= 50)).toBe(true)
    expect(chunks.join(' ')).toBe(long)
  })

  it('handles text without any punctuation', () => {
    expect(splitText('no punctuation here')).toEqual(['no punctuation here'])
  })

  it('collapses messy whitespace', () => {
    expect(splitText('Hi   there.\n\nBye.')).toEqual(['Hi there. Bye.'])
  })
})

describe('concatAudio', () => {
  it('joins clips with silence between them', () => {
    const out = concatAudio([new Float32Array([1, 1]), new Float32Array([2])], 10, 0.2)
    expect([...out]).toEqual([1, 1, 0, 0, 2])
  })

  it('does not add a gap after a single clip', () => {
    expect(concatAudio([new Float32Array([0.5])], 24000).length).toBe(1)
  })
})

describe('encodeWav', () => {
  it('writes a valid 16-bit mono header', () => {
    const wav = encodeWav(new Float32Array(100), 24000)
    const v = new DataView(wav)
    const tag = (o) => String.fromCharCode(v.getUint8(o), v.getUint8(o + 1), v.getUint8(o + 2), v.getUint8(o + 3))
    expect(tag(0)).toBe('RIFF')
    expect(tag(8)).toBe('WAVE')
    expect(tag(12)).toBe('fmt ')
    expect(v.getUint16(20, true)).toBe(1)
    expect(v.getUint16(22, true)).toBe(1)
    expect(v.getUint32(24, true)).toBe(24000)
    expect(v.getUint16(34, true)).toBe(16)
    expect(tag(36)).toBe('data')
    expect(v.getUint32(40, true)).toBe(200)
    expect(wav.byteLength).toBe(244)
    expect(v.getUint32(4, true)).toBe(wav.byteLength - 8)
  })

  it('converts and clips samples', () => {
    const v = new DataView(encodeWav(new Float32Array([0, 1, -1, 2, -2, 0.5]), 8000))
    const s = (i) => v.getInt16(44 + i * 2, true)
    expect([s(0), s(1), s(2), s(3), s(4)]).toEqual([0, 32767, -32768, 32767, -32768])
    expect(s(5)).toBe(Math.trunc(0.5 * 0x7fff))
  })
})
