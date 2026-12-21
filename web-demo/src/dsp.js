// Audio processing for delivery styles. A port of backend/dsp.py. Plain JavaScript, no libraries, so
// it runs in the browser worker. Audio is a Float32Array of mono samples.

export const MODEL_SPEED_RANGE = [0.5, 2.0]
const PEAK_LIMIT = 0.98
const WHISPER_SMOOTH_BINS = 13

/** Python's round(): halves go to the even number (the backend rounds this way, so lengths match). */
function roundHalfEven(x) {
  const floor = Math.floor(x)
  const diff = x - floor
  if (diff < 0.5) return floor
  if (diff > 0.5) return floor + 1
  return floor % 2 === 0 ? floor : floor + 1
}

/** What to ask the model for so the final pace is delivery.speed once the pitch has been shifted. */
export function planGeneration(delivery, [low, high] = MODEL_SPEED_RANGE) {
  const ratio = 2 ** (delivery.pitch / 12)
  return { speed: Math.min(Math.max(delivery.speed / ratio, low), high), ratio }
}

/** Play the audio back `ratio` times as fast: the pitch moves by ratio and the length by 1/ratio. */
export function shiftPitch(audio, ratio) {
  if (Math.abs(ratio - 1) < 1e-3 || audio.length < 2) return audio
  const length = Math.max(2, roundHalfEven(audio.length / ratio))
  const out = new Float32Array(length)
  const last = audio.length - 1
  for (let i = 0; i < length; i++) {
    const position = i * ratio
    if (position >= last) {
      out[i] = audio[last]
    } else {
      const index = Math.floor(position)
      const fraction = position - index
      out[i] = audio[index] + (audio[index + 1] - audio[index]) * fraction
    }
  }
  return out
}

// --- FFT (radix-2, in place, on separate real and imaginary arrays) ---

function fft(re, im, inverse = false) {
  const n = re.length
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1
    for (; j & bit; bit >>= 1) j ^= bit
    j ^= bit
    if (i < j) {
      ;[re[i], re[j]] = [re[j], re[i]]
      ;[im[i], im[j]] = [im[j], im[i]]
    }
  }
  for (let size = 2; size <= n; size <<= 1) {
    const angle = ((inverse ? 2 : -2) * Math.PI) / size
    const wr = Math.cos(angle)
    const wi = Math.sin(angle)
    for (let start = 0; start < n; start += size) {
      let cr = 1
      let ci = 0
      for (let k = 0; k < size / 2; k++) {
        const a = start + k
        const b = a + size / 2
        const tr = re[b] * cr - im[b] * ci
        const ti = re[b] * ci + im[b] * cr
        re[b] = re[a] - tr
        im[b] = im[a] - ti
        re[a] += tr
        im[a] += ti
        const next = cr * wr - ci * wi
        ci = cr * wi + ci * wr
        cr = next
      }
    }
  }
  if (inverse) {
    for (let i = 0; i < n; i++) {
      re[i] /= n
      im[i] /= n
    }
  }
}

/** FFT of real samples whose count is a power of two: returns the n/2+1 non-negative-frequency bins. */
export function rfft(samples) {
  const n = samples.length
  const re = Float64Array.from(samples)
  const im = new Float64Array(n)
  fft(re, im)
  return { re: re.slice(0, n / 2 + 1), im: im.slice(0, n / 2 + 1) }
}

/** Inverse of rfft for `n` samples (the imaginary parts of the first and last bin are ignored, as in numpy). */
export function irfft(spectrum, n) {
  const re = new Float64Array(n)
  const im = new Float64Array(n)
  const half = n / 2
  for (let k = 0; k <= half; k++) {
    re[k] = spectrum.re[k]
    im[k] = k === 0 || k === half ? 0 : spectrum.im[k]
    if (k > 0 && k < half) {
      re[n - k] = spectrum.re[k]
      im[n - k] = -spectrum.im[k]
    }
  }
  fft(re, im, true)
  return re
}

const nextPowerOfTwo = (n) => 2 ** Math.ceil(Math.log2(Math.max(n, 2)))

/**
 * Roll off the high frequencies: 0 leaves the audio alone, 1 cuts above roughly 3.6 kHz. A length that
 * is not a power of two is padded with silence for the filter, which is exact for power-of-two lengths
 * and differs from the Python version only in the last few samples otherwise.
 */
export function soften(audio, sampleRate, amount) {
  const a = Math.min(Math.max(amount, 0), 1)
  if (a <= 0 || audio.length < 2) return audio
  const cutoff = (sampleRate / 2) * 0.3 ** a
  const size = nextPowerOfTwo(audio.length)
  const padded = new Float64Array(size)
  padded.set(audio)
  const spectrum = rfft(padded)
  for (let k = 0; k < spectrum.re.length; k++) {
    const gain = 1 / Math.sqrt(1 + ((k * sampleRate) / size / cutoff) ** 4) // second-order Butterworth shape
    spectrum.re[k] *= gain
    spectrum.im[k] *= gain
  }
  return Float32Array.from(irfft(spectrum, size).subarray(0, audio.length))
}

// --- whisper ---

/** A small seeded random generator (mulberry32), so a whisper is the same every time. */
function seededRandom(seed) {
  let state = seed >>> 0
  return () => {
    state = (state + 0x6d2b79f5) >>> 0
    let t = state
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

function gaussianNoise(length, seed) {
  const random = seededRandom(seed)
  const out = new Float64Array(length)
  for (let i = 0; i < length; i += 2) {
    const radius = Math.sqrt(-2 * Math.log(random() + 1e-12))
    const angle = 2 * Math.PI * random()
    out[i] = radius * Math.cos(angle)
    if (i + 1 < length) out[i + 1] = radius * Math.sin(angle)
  }
  return out
}

/** Moving average along frequency, with the edge bins repeated, like the Python version. */
function smoothOverFrequency(magnitude, width) {
  const left = Math.floor(width / 2)
  const out = new Float64Array(magnitude.length)
  for (let j = 0; j < magnitude.length; j++) {
    let sum = 0
    for (let i = j - left; i < j - left + width; i++) sum += magnitude[Math.min(Math.max(i, 0), magnitude.length - 1)]
    out[j] = sum / width
  }
  return out
}

/**
 * Keep the loudness shape and spectral colour of the speech but drive it with noise instead of the voice:
 * a whisper has no pitch, only breath. An approximation, meant for sentence-sized pieces.
 */
export function whisperize(audio, amount, seed = 0) {
  const mix = Math.min(Math.max(amount, 0), 1)
  if (mix <= 0 || audio.length < 2) return audio
  const size = 1024
  const hop = 256
  const window = Float64Array.from({ length: size }, (_, i) => 0.5 - 0.5 * Math.cos((2 * Math.PI * i) / (size - 1)))
  const padded = new Float64Array(audio.length + 2 * size)
  padded.set(audio, size)
  const frames = 1 + Math.floor((padded.length - size) / hop)
  const noise = gaussianNoise(padded.length, seed)
  const out = new Float64Array(padded.length)
  const norm = new Float64Array(padded.length)
  const piece = new Float64Array(size)

  for (let f = 0; f < frames; f++) {
    const start = f * hop
    for (let i = 0; i < size; i++) piece[i] = padded[start + i] * window[i]
    const spectrum = rfft(piece)
    const magnitude = smoothOverFrequency(spectrum.re.map((re, k) => Math.hypot(re, spectrum.im[k])), WHISPER_SMOOTH_BINS)
    for (let i = 0; i < size; i++) piece[i] = noise[start + i] * window[i]
    const shaped = rfft(piece)
    for (let k = 0; k < shaped.re.length; k++) {
      const length = Math.hypot(shaped.re[k], shaped.im[k]) + 1e-9 // keep only the phase of the noise
      shaped.re[k] = (magnitude[k] * shaped.re[k]) / length
      shaped.im[k] = (magnitude[k] * shaped.im[k]) / length
    }
    const time = irfft(shaped, size)
    for (let i = 0; i < size; i++) {
      out[start + i] += time[i] * window[i]
      norm[start + i] += window[i] * window[i]
    }
  }

  const result = new Float64Array(audio.length)
  let energyIn = 0
  let energyOut = 0
  for (let i = 0; i < audio.length; i++) {
    result[i] = out[size + i] / Math.max(norm[size + i], 1e-6)
    energyIn += audio[i] * audio[i]
    energyOut += result[i] * result[i]
  }
  const rmsIn = Math.sqrt(energyIn / audio.length)
  const rmsOut = Math.sqrt(energyOut / audio.length)
  const scale = rmsOut > 1e-9 ? rmsIn / rmsOut : 1
  return Float32Array.from(audio, (v, i) => (1 - mix) * v + mix * result[i] * scale)
}

// --- loudness, finishing and joining ---

export function applyGain(audio, gainDb) {
  if (Math.abs(gainDb) < 1e-6) return audio
  const factor = 10 ** (gainDb / 20)
  return Float32Array.from(audio, (v) => v * factor)
}

export function limitPeak(audio, ceiling = PEAK_LIMIT) {
  let peak = 0
  for (const v of audio) peak = Math.max(peak, Math.abs(v))
  if (peak <= ceiling) return audio
  const factor = ceiling / peak
  return Float32Array.from(audio, (v) => v * factor)
}

/** Everything that happens after the model has produced the audio. */
export function finish(audio, sampleRate, delivery, pitchRatio) {
  let out = shiftPitch(audio, pitchRatio)
  out = soften(out, sampleRate, delivery.softness)
  out = whisperize(out, delivery.whisper)
  out = applyGain(out, delivery.gain_db)
  return limitPeak(out)
}

/** Concatenate pieces with silence between them (gaps[i] seconds after parts[i]) and a tiny fade at each join. */
export function joinWithPauses(parts, gaps, sampleRate, fadeSeconds = 0.01) {
  if (gaps.length !== Math.max(parts.length - 1, 0)) throw new Error('need exactly one gap between each pair of parts')
  if (parts.length === 0) return new Float32Array(0)
  const fade = Math.trunc(fadeSeconds * sampleRate)
  const faded = parts.map((part) => {
    const p = Float32Array.from(part)
    const n = Math.min(fade, Math.floor(p.length / 2))
    for (let i = 0; i < n; i++) {
      const ramp = n > 1 ? i / (n - 1) : 0 // 0 up to 1, like numpy's linspace
      p[i] *= ramp
      p[p.length - 1 - i] *= ramp
    }
    return p
  })
  const silence = gaps.map((g) => roundHalfEven(Math.max(g, 0) * sampleRate))
  const total = faded.reduce((sum, p) => sum + p.length, 0) + silence.reduce((sum, s) => sum + s, 0)
  const out = new Float32Array(total)
  let offset = 0
  faded.forEach((p, i) => {
    out.set(p, offset)
    offset += p.length + (i < silence.length ? silence[i] : 0)
  })
  return out
}
