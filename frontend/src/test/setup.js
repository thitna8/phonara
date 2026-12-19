import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'

let counter = 0

beforeEach(() => {
  // jsdom has no object URLs; hand out predictable fake ones.
  URL.createObjectURL = vi.fn(() => `blob:mock-${++counter}`)
  URL.revokeObjectURL = vi.fn()
  if (!globalThis.crypto?.randomUUID) {
    Object.defineProperty(globalThis, 'crypto', {
      value: { randomUUID: () => `id-${++counter}` },
      configurable: true,
    })
  }
})

afterEach(() => {
  cleanup()
  localStorage.clear()
  vi.unstubAllGlobals()
})
