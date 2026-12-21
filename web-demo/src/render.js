// Turns a script with delivery styles into one narration. A port of backend/render.py.
// Every sentence is spoken with its section's delivery and the pieces are joined with pauses that follow it.
import { paragraphGap, sentenceGap } from './delivery.js'
import { finish, joinWithPauses, planGeneration } from './dsp.js'
import { parseScript, selectionDelivery } from './script.js'

const SENTENCE = /[^.!?]+(?:[.!?]+["')\]]*|$)/g
const PARAGRAPH_BREAK = /\n\s*\n/

/** Paragraphs, each a list of sentences. A fragment with no letters is joined to the sentence before it. */
export function splitParagraphs(text) {
  const paragraphs = []
  for (const block of text.trim().split(PARAGRAPH_BREAK)) {
    const sentences = []
    for (const match of block.split(/\s+/).filter(Boolean).join(' ').match(SENTENCE) ?? []) {
      const piece = match.trim()
      if (!piece) continue
      if (!/[\p{L}\p{N}]/u.test(piece)) {
        if (sentences.length) sentences[sentences.length - 1] += piece // trailing "..." or "!" belongs to the sentence before
        continue
      }
      sentences.push(piece)
    }
    if (sentences.length) paragraphs.push(sentences)
  }
  return paragraphs
}

/** The sentences to speak, each with its delivery and what follows it: sentence, paragraph, section or end. */
export function buildUnits(script, fallback) {
  const sections = parseScript(script, fallback)
  const units = []
  sections.forEach((section, si) => {
    const delivery = selectionDelivery(section.selection)
    const paragraphs = splitParagraphs(section.text)
    paragraphs.forEach((sentences, pi) => {
      sentences.forEach((sentence, ci) => {
        let after
        if (ci < sentences.length - 1) after = 'sentence'
        else if (pi < paragraphs.length - 1) after = 'paragraph'
        else after = si < sections.length - 1 ? 'section' : 'end'
        units.push({ sentence, delivery, after })
      })
    })
  })
  if (units.length === 0) throw new Error('The script has no text to speak')
  return units
}

/**
 * Speak a script. `synth(text, speed)` is the model call and may be async. Returns the audio and calls
 * `progress(done, total)` after every sentence.
 */
export async function renderScript({ synth, script, sampleRate, fallback, progress }) {
  const units = buildUnits(script, fallback)
  const parts = []
  const gaps = []
  for (let i = 0; i < units.length; i++) {
    const { sentence, delivery, after } = units[i]
    const plan = planGeneration(delivery)
    parts.push(finish(await synth(sentence, plan.speed), sampleRate, delivery, plan.ratio))
    progress?.(i + 1, units.length)
    if (after === 'sentence') gaps.push(sentenceGap(delivery))
    else if (after === 'paragraph') gaps.push(paragraphGap(delivery))
    else if (after === 'section') gaps.push(Math.max(paragraphGap(delivery), paragraphGap(units[i + 1].delivery)))
  }
  return joinWithPauses(parts, gaps, sampleRate)
}
