import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

// In development the React app runs on :5173 and forwards API calls to the Python backend on :8000,
// so the browser sees one origin (no CORS problems, downloads work).
const backend = 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    setupFiles: './src/test/setup.js',
    css: false,
  },
  server: {
    port: 5173,
    proxy: {
      '/health': backend,
      '/voices': backend,
      '/tts': backend,
      '/clone': backend,
    },
  },
})
