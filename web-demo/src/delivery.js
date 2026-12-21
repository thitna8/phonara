// Delivery styles for the browser demo. A port of backend/delivery.py: the style numbers come from
// delivery-data.json, which scripts/export_web_demo_data.py writes from the Python code.
import data from './delivery-data.json'

export const STYLES = data.styles
export const STYLE_BY_ID = Object.fromEntries(STYLES.map((s) => [s.id, s]))
export const LIMITS = data.limits // { speed: [min, max], ... }
export const PACE_RANGE = data.paceRange
export const NEUTRAL = { speed: 1, pitch: 0, pause: 1, gain_db: 0, softness: 0, whisper: 0 }

const pairKey = (a, b) => [a, b].sort().join('|')
const CONFLICTS = new Set(data.conflicts.map(([a, b]) => pairKey(a, b)))

export class UnknownStyleError extends Error {}
export class StyleConflictError extends Error {}

const clamp = (value, [low, high]) => Math.max(low, Math.min(high, value))

export const sentenceGap = (delivery) => data.sentenceGapSeconds * delivery.pause
export const paragraphGap = (delivery) => data.paragraphGapSeconds * delivery.pause

/** The ids of the styles that cannot be combined with this one. */
export const conflictsOf = (id) => STYLES.filter((s) => CONFLICTS.has(pairKey(id, s.id))).map((s) => s.id)

export function findConflicts(ids) {
  const unique = [...new Set(ids)]
  const found = []
  unique.forEach((a, i) => {
    for (const b of unique.slice(i + 1)) if (CONFLICTS.has(pairKey(a, b))) found.push([a, b])
  })
  return found
}

/** Throw a readable error if a style is unknown or two styles cannot be combined. */
export function checkStyles(ids) {
  for (const id of ids) {
    if (!STYLE_BY_ID[id]) {
      throw new UnknownStyleError(`Unknown style '${id}'. Known styles: ${STYLES.map((s) => s.id).join(', ')}`)
    }
  }
  const pairs = findConflicts(ids)
  if (pairs.length) {
    const text = pairs.map(([a, b]) => `${STYLE_BY_ID[a].name} and ${STYLE_BY_ID[b].name}`).join('; ')
    throw new StyleConflictError(`These styles cannot be combined: ${text}`)
  }
}

/** Blend styles into one set of controls. intensity (0..1) scales every effect, pace multiplies the speed. */
export function combine(ids = [], intensity = 1, pace = 1) {
  checkStyles(ids)
  const k = clamp(Number(intensity), [0, 1])
  let speed = 1
  let pitch = 0
  let pause = 1
  let gain = 0
  let soft = 0
  let whisper = 0
  for (const id of new Set(ids)) {
    const e = STYLE_BY_ID[id].effect
    speed *= e.speed ** k
    pause *= e.pause ** k
    pitch += e.pitch * k
    gain += e.gain_db * k
    soft += e.softness * k
    whisper += e.whisper * k
  }
  speed *= clamp(Number(pace), PACE_RANGE)
  return {
    speed: clamp(speed, LIMITS.speed),
    pitch: clamp(pitch, LIMITS.pitch),
    pause: clamp(pause, LIMITS.pause),
    gain_db: clamp(gain, LIMITS.gain_db),
    softness: clamp(soft, LIMITS.softness),
    whisper: clamp(whisper, LIMITS.whisper),
  }
}
