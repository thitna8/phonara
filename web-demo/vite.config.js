import { defineConfig } from 'vitest/config'

// base './' lets the built site work from any sub-path, such as https://<user>.github.io/phonara/
export default defineConfig({
  base: './',
  worker: { format: 'es' },
  build: { target: 'es2022' },
  server: { fs: { allow: ['..'] } }, // the editor shares frontend/src/markup.js with the full app
  test: { environment: 'node' },
})
