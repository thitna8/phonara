// Runs the Kokoro model off the main thread so the page stays responsive.
import { KokoroTTS } from 'kokoro-js'
import { concatAudio, encodeWav, splitText } from './audio.js'
import { renderScript } from './render.js'

const SAMPLE_RATE = 24000 // Kokoro always speaks at 24 kHz
const MODEL_ID = 'onnx-community/Kokoro-82M-v1.0-ONNX'
let modelPromise = null
let device = ''

const post = (message, transfer) => self.postMessage(message, transfer)

function loadModel() {
  if (!modelPromise) {
    modelPromise = createModel().catch((error) => {
      modelPromise = null // allow a retry after a failed download
      throw error
    })
  }
  return modelPromise
}

async function createModel() {
  const files = new Map()
  const onProgress = (info) => {
    if (info.status !== 'progress' || !info.total) return
    files.set(info.file, { loaded: info.loaded, total: info.total })
    let loaded = 0
    let total = 0
    for (const f of files.values()) {
      loaded += f.loaded
      total += f.total
    }
    post({ type: 'progress', percent: Math.round((loaded / total) * 100) })
  }

  let hasGpu = false
  try {
    hasGpu = Boolean(self.navigator?.gpu && (await self.navigator.gpu.requestAdapter()))
  } catch {
    hasGpu = false
  }
  if (hasGpu) {
    try {
      const tts = await KokoroTTS.from_pretrained(MODEL_ID, { dtype: 'fp32', device: 'webgpu', progress_callback: onProgress })
      device = 'WebGPU'
      return tts
    } catch {
      post({ type: 'note', text: 'Graphics acceleration is not available here, so the CPU is used instead.' })
    }
  }
  const tts = await KokoroTTS.from_pretrained(MODEL_ID, { dtype: 'q8', device: 'wasm', progress_callback: onProgress })
  device = 'CPU'
  return tts
}

function friendlyError(error) {
  const message = String(error?.message ?? error)
  if (/fetch|network|load failed/i.test(message)) {
    return 'Could not download the speech model. Check your internet connection and try again.'
  }
  return message
}

self.onmessage = async ({ data }) => {
  try {
    if (data.type === 'load') {
      await loadModel()
      post({ type: 'ready', device })
    } else if (data.type === 'generate') {
      const tts = await loadModel()
      post({ type: 'ready', device })
      const started = performance.now()
      const chunks = splitText(data.text)
      const parts = []
      let sampleRate = 24000
      for (let i = 0; i < chunks.length; i++) {
        post({ type: 'chunk', done: i, total: chunks.length })
        const audio = await tts.generate(chunks[i], { voice: data.voice, speed: data.speed })
        parts.push(audio.audio)
        sampleRate = audio.sampling_rate
      }
      const samples = concatAudio(parts, sampleRate)
      const wav = encodeWav(samples, sampleRate)
      post(
        { type: 'done', wav, audioSeconds: samples.length / sampleRate, seconds: (performance.now() - started) / 1000, device },
        [wav],
      )
    } else if (data.type === 'narrate') {
      const tts = await loadModel()
      post({ type: 'ready', device })
      const started = performance.now()
      post({ type: 'chunk', done: 0, total: 1 })
      const samples = await renderScript({
        synth: async (text, speed) => (await tts.generate(text, { voice: data.voice, speed })).audio,
        script: data.script,
        sampleRate: SAMPLE_RATE,
        fallback: { styles: data.styles, intensity: data.intensity, pace: data.pace },
        progress: (done, total) => post({ type: 'chunk', done: Math.min(done, total - 1), total }),
      })
      const wav = encodeWav(samples, SAMPLE_RATE)
      post(
        { type: 'done', wav, audioSeconds: samples.length / SAMPLE_RATE, seconds: (performance.now() - started) / 1000, device },
        [wav],
      )
    }
  } catch (error) {
    post({ type: 'error', message: friendlyError(error) })
  }
}
