// Checks the JavaScript port of the delivery engine against what the Python backend produces for the same
// inputs (fixtures/golden.json, written by scripts/export_web_demo_data.py), plus tests of its own.
import { describe, expect, it } from 'vitest'
import { StyleConflictError, UnknownStyleError, STYLES, checkStyles, combine, conflictsOf } from './delivery.js'
import {
  applyGain, finish, irfft, joinWithPauses, limitPeak, planGeneration, rfft, shiftPitch, soften, whisperize,
} from './dsp.js'
import golden from './fixtures/golden.json'
import { buildUnits, renderScript, splitParagraphs } from './render.js'
import { ScriptError, parseScript } from './script.js'

const SR = 24000
const signal = (n = 1024) =>
  Float32Array.from({ length: n }, (_, i) => {
    const t = i / SR
    return 0.3 * Math.sin(2 * Math.PI * 220 * t) + 0.15 * Math.sin(2 * Math.PI * 440 * t) + 0.05 * Math.sin(2 * Math.PI * 3000 * t)
  })
const fakeSynth = (text, speed) => {
  const n = Math.trunc((text.length * 120) / speed)
  return Float32Array.from({ length: n }, (_, i) => 0.2 * Math.sin((2 * Math.PI * (150 + (text.length % 40)) * i) / SR))
}
const rms = (a) => Math.sqrt(a.reduce((s, v) => s + v * v, 0) / a.length)

function expectClose(actual, expected, tolerance = 1e-5) {
  expect(actual.length).toBe(expected.length)
  let worst = 0
  for (let i = 0; i < expected.length; i++) worst = Math.max(worst, Math.abs(actual[i] - expected[i]))
  expect(worst).toBeLessThan(tolerance)
}

/** How voiced a signal is: the strongest normalised autocorrelation for pitches between 60 and 400 Hz. */
function periodicity(a) {
  const x = Array.from(a.subarray(2000, 2000 + 4000))
  let energy = 0
  for (const v of x) energy += v * v
  let best = 0
  for (let lag = 60; lag <= 400; lag++) {
    let sum = 0
    for (let i = 0; i + lag < x.length; i++) sum += x[i] * x[i + lag]
    best = Math.max(best, sum / energy)
  }
  return best
}
const voiced = (n = 12000) =>
  Float32Array.from({ length: n }, (_, i) => {
    let v = 0
    for (let h = 1; h <= 20; h++) v += Math.sin((2 * Math.PI * 120 * h * i) / SR) / h
    return 0.1 * v
  })

describe('styles and how they combine (same as Python)', () => {
  it.each(golden.combine.map((c, i) => [i, c]))('case %i gives the Python result', (_, c) => {
    const got = combine(c.styles, c.intensity, c.pace)
    for (const [name, value] of Object.entries(c.delivery)) expect(got[name]).toBeCloseTo(value, 9)
  })

  it('plans the model speed and pitch ratio like Python', () => {
    for (const p of golden.plan) {
      const plan = planGeneration(p.delivery)
      expect(plan.speed).toBeCloseTo(p.speed, 9)
      expect(plan.ratio).toBeCloseTo(p.ratio, 9)
    }
  })

  it('knows all 15 styles and which ones clash', () => {
    expect(STYLES).toHaveLength(15)
    expect(conflictsOf('whispering').sort()).toEqual(['angry', 'confident', 'dramatic', 'excited'])
    expect(conflictsOf('deep-mysterious')).toEqual([])
  })

  it('explains unknown and clashing styles', () => {
    expect(() => checkStyles(['nope'])).toThrow(UnknownStyleError)
    expect(() => checkStyles(['whispering', 'excited'])).toThrow(StyleConflictError)
    expect(() => checkStyles(['whispering', 'excited'])).toThrow('Whispering and Excited')
  })
})

describe('reading a script (same as Python)', () => {
  const shape = (s) => ({
    text: s.text, start: s.start, end: s.end, tagged: s.tagged,
    styles: s.selection.styles, intensity: s.selection.intensity, pace: s.selection.pace,
  })

  it.each(golden.parse.map((c, i) => [i, c]))('script %i gives the same sections or error', (_, c) => {
    if (c.error) {
      let caught
      try {
        parseScript(c.script)
      } catch (e) {
        caught = e
      }
      expect(caught).toBeInstanceOf(ScriptError)
      expect({ message: caught.message, position: caught.position, line: caught.line }).toEqual(c.error)
    } else {
      expect(parseScript(c.script).map(shape)).toEqual(c.sections)
    }
  })

  it('applies the whole-script style to untagged text only', () => {
    const c = golden.parseWithDefault
    expect(parseScript(c.script, { ...c.default, pace: 1 }).map(shape)).toEqual(c.sections)
  })

  it('rejects a whole-script style that is unknown, without a line number', () => {
    expect(() => parseScript('Hi', { styles: ['nope'], intensity: 1, pace: 1 })).toThrow(/^Unknown style 'nope'\. Known styles: [^(]*$/)
  })
})

describe('splitting into sentences (same as Python)', () => {
  it.each(golden.paragraphs.map((c) => [c.text.slice(0, 30), c]))('%s', (_, c) => {
    expect(splitParagraphs(c.text)).toEqual(c.paragraphs)
  })
})

describe('audio processing (same as Python)', () => {
  const x = signal()

  it('shifts the pitch by resampling', () => {
    for (const c of golden.shiftPitch) expectClose(shiftPitch(x, c.ratio), c.out)
  })

  it('softens the high frequencies', () => {
    for (const c of golden.soften) expectClose(soften(x, SR, c.amount), c.out)
  })

  it('changes the loudness and limits the peak', () => {
    expectClose(applyGain(x, golden.gain.db), golden.gain.out)
    expectClose(limitPeak(x.map((v) => v * 3)), golden.limit)
  })

  it('joins pieces with pauses and fades', () => {
    const { lengths, gaps, out } = golden.join
    const parts = [x.subarray(0, lengths[0]), x.subarray(200, 200 + lengths[1]), x.subarray(500, 500 + lengths[2])]
    expectClose(joinWithPauses(parts, gaps, SR), out)
  })

  it('renders whole scripts with the same timing and shape', async () => {
    for (const c of golden.render) {
      const audio = await renderScript({
        synth: async (text, speed) => fakeSynth(text, speed),
        script: c.script,
        sampleRate: SR,
        fallback: { ...c.default, pace: 1 },
      })
      expect(audio.length).toBe(c.length)
      expectClose(audio.filter((_, i) => i % 40 === 0), c.every40th, 2e-4)
    }
  })
})

describe('the FFT', () => {
  it('turns samples into a spectrum and back', () => {
    const x = signal(256)
    expectClose(Float32Array.from(irfft(rfft(x), 256)), x, 1e-9)
  })

  it('puts a pure tone in the right bin', () => {
    const n = 1024
    const tone = Float32Array.from({ length: n }, (_, i) => Math.sin((2 * Math.PI * 64 * i) / n))
    const { re, im } = rfft(tone)
    const magnitude = re.map((r, k) => Math.hypot(r, im[k]))
    expect(magnitude.indexOf(Math.max(...magnitude))).toBe(64)
  })
})

describe('shift, soften and gain behave sensibly', () => {
  it('leaves audio alone when there is nothing to do', () => {
    const x = signal(300)
    expect(shiftPitch(x, 1.0005)).toBe(x)
    expect(soften(x, SR, 0)).toBe(x)
    expect(applyGain(x, 0)).toBe(x)
    expect(limitPeak(x)).toBe(x)
    expect(shiftPitch(new Float32Array(1), 0.5)).toHaveLength(1)
  })

  it('makes a lower voice longer and a higher one shorter', () => {
    expect(shiftPitch(signal(1000), 0.5)).toHaveLength(2000)
    expect(shiftPitch(signal(1000), 2)).toHaveLength(500)
  })

  it('keeps the length when softening audio that is not a power of two long', () => {
    const x = signal(1500)
    const out = soften(x, SR, 1)
    expect(out).toHaveLength(1500)
    expect(rms(out)).toBeLessThan(rms(x)) // the 3 kHz part is reduced
  })

  it('caps the peak at 0.98', () => {
    expect(Math.max(...limitPeak(Float32Array.from([0.5, -2, 1])).map(Math.abs))).toBeCloseTo(0.98, 6)
  })

  it('needs one gap between each pair of pieces', () => {
    expect(() => joinWithPauses([new Float32Array(10), new Float32Array(10)], [], SR)).toThrow(/one gap/)
    expect(joinWithPauses([], [], SR)).toHaveLength(0)
  })
})

describe('whisper', () => {
  const v = voiced()

  it('removes the pitch but keeps the loudness', () => {
    const w = whisperize(v, 1)
    expect(w).toHaveLength(v.length)
    expect(periodicity(v)).toBeGreaterThan(0.9)
    expect(periodicity(w)).toBeLessThan(0.35)
    expect(rms(w) / rms(v)).toBeCloseTo(1, 1)
  })

  it('is the same every time, and leaves the voice alone at zero', () => {
    expect(whisperize(v, 1)).toEqual(whisperize(v, 1))
    expect(whisperize(v, 0)).toBe(v)
  })

  it('follows the loudness of the speech', () => {
    const loud = Float32Array.from(v, (s, i) => (i < v.length / 2 ? s : s * 0.05))
    const w = whisperize(loud, 1)
    expect(rms(w.subarray(1000, 5000))).toBeGreaterThan(5 * rms(w.subarray(7000, 11000)))
  })

  it('mixes with the original when the amount is below one', () => {
    expect(periodicity(whisperize(v, 0.5))).toBeGreaterThan(periodicity(whisperize(v, 1)))
  })
})

describe('finishing a sentence', () => {
  it('moves the pitch, softens, adds gain and stays below the limit', () => {
    const d = combine(['low-ominous'])
    const plan = planGeneration(d)
    const out = finish(signal(2048), SR, d, plan.ratio)
    expect(out.length).toBeGreaterThan(2048) // a deeper voice is played back slower
    expect(Math.max(...out.map(Math.abs))).toBeLessThanOrEqual(0.98 + 1e-6)
  })
})

describe('rendering', () => {
  it('lists each sentence with its delivery and what follows it', () => {
    const units = buildUnits('[sad]One. Two.[/]\n\nThree.', { styles: [], intensity: 1, pace: 1 })
    expect(units.map((u) => [u.sentence, u.after])).toEqual([['One.', 'sentence'], ['Two.', 'section'], ['Three.', 'end']])
    expect(units[0].delivery.pitch).toBeLessThan(0)
    expect(units[2].delivery.pitch).toBe(0)
  })

  it('refuses a script with nothing to say', () => {
    expect(() => buildUnits('[sad]   [/]', { styles: [], intensity: 1, pace: 1 })).toThrow('no text to speak')
  })

  it('reports progress after every sentence and asks the model for the planned speed', async () => {
    const asked = []
    const progress = []
    await renderScript({
      synth: async (text, speed) => {
        asked.push([text, speed])
        return fakeSynth(text, speed)
      },
      script: '[slow-deliberate]Slow one. Another.[/]',
      sampleRate: SR,
      fallback: { styles: [], intensity: 1, pace: 1 },
      progress: (done, total) => progress.push([done, total]),
    })
    expect(progress).toEqual([[1, 2], [2, 2]])
    expect(asked.map((a) => a[1])).toEqual([0.8, 0.8])
  })

  it('does not hide a whisper behind the sentence order', async () => {
    const audio = await renderScript({
      synth: async (text, speed) => voiced(Math.trunc((text.length * 400) / speed)),
      script: '[whispering]Quiet words in the dark.[/]',
      sampleRate: SR,
      fallback: { styles: [], intensity: 1, pace: 1 },
    })
    expect(audio.length).toBeGreaterThan(6000)
    expect(periodicity(audio)).toBeLessThan(0.35)
  })
})
