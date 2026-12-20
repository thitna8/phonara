import './style.css'
import { VOICES } from './voices.js'

const $ = (id) => document.getElementById(id)
const MAX_CHARS = 10000

const worker = new Worker(new URL('./worker.js', import.meta.url), { type: 'module' })
let busy = false
let modelReady = false
let resultUrl = ''

// --- form setup ---
for (const group of [...new Set(VOICES.map((v) => v.group))]) {
  const optgroup = document.createElement('optgroup')
  optgroup.label = group
  for (const v of VOICES.filter((x) => x.group === group)) {
    const option = document.createElement('option')
    option.value = v.id
    option.textContent = v.name
    optgroup.append(option)
  }
  $('voice').append(optgroup)
}

function updateCount() {
  const n = $('text').value.length
  $('count').textContent = `${n.toLocaleString()} / ${MAX_CHARS.toLocaleString()} characters`
  $('go').disabled = busy || !$('text').value.trim()
}
$('text').addEventListener('input', updateCount)
$('speed').addEventListener('input', () => {
  $('speed-label').textContent = `Speed: ${Number($('speed').value).toFixed(2)}×`
})
updateCount()

// --- status helpers ---
function setStatus(kind, text) {
  $('status').className = `status status-${kind}`
  $('status-text').textContent = text
}
function showError(message) {
  $('error').textContent = message
  $('error').hidden = !message
}
function setBusy(value) {
  busy = value
  $('go').textContent = value ? 'Generating…' : 'Generate speech'
  updateCount()
}

// --- worker messages ---
worker.onmessage = ({ data }) => {
  if (data.type === 'progress') {
    $('loadbar').hidden = false
    $('loadfill').style.width = `${Math.max(data.percent, 4)}%`
    $('loadtext').textContent = `Downloading the speech model (one time only): ${data.percent}%`
    setStatus('loading', 'Downloading the model…')
  } else if (data.type === 'note') {
    $('hint').textContent = data.text
  } else if (data.type === 'ready') {
    modelReady = true
    $('loadbar').hidden = true
    setStatus('ok', `Model ready (${data.device})`)
  } else if (data.type === 'chunk') {
    $('hint').textContent = data.total > 1 ? `Part ${data.done + 1} of ${data.total}…` : ''
  } else if (data.type === 'done') {
    if (resultUrl) URL.revokeObjectURL(resultUrl)
    resultUrl = URL.createObjectURL(new Blob([data.wav], { type: 'audio/wav' }))
    const voice = VOICES.find((v) => v.id === $('voice').value)
    $('r-voice').textContent = voice?.name ?? $('voice').value
    $('r-meta').textContent = `${data.audioSeconds.toFixed(1)} s of audio, made in ${data.seconds.toFixed(1)} s on ${data.device}`
    $('r-audio').src = resultUrl
    $('r-download').href = resultUrl
    $('results').hidden = false
    $('hint').textContent = ''
    setBusy(false)
    $('r-audio').play().catch(() => {}) // some browsers block autoplay; the player is still there
  } else if (data.type === 'error') {
    showError(data.message)
    $('loadbar').hidden = true
    $('hint').textContent = ''
    setStatus(modelReady ? 'ok' : 'offline', modelReady ? 'Model ready' : 'Model not loaded')
    setBusy(false)
  }
}
worker.onerror = (event) => {
  showError(`The speech engine could not start: ${event.message || 'unknown error'}`)
  setBusy(false)
}

// --- generate ---
$('go').addEventListener('click', () => {
  const text = $('text').value.trim()
  if (!text || busy) return
  showError('')
  setBusy(true)
  if (!modelReady) {
    $('loadbar').hidden = false
    $('loadtext').textContent = 'Preparing the speech model…'
    setStatus('loading', 'Loading the model…')
  }
  worker.postMessage({ type: 'generate', text: text.slice(0, MAX_CHARS), voice: $('voice').value, speed: Number($('speed').value) })
})
