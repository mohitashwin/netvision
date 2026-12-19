import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5174,
    strictPort: true,
    proxy: {
      // Backend dev server (Phase 2+: python -m app.main on 8001).
      '/api': { target: 'http://127.0.0.1:8001', changeOrigin: true },
      '/healthz': { target: 'http://127.0.0.1:8001', changeOrigin: true },
      '/readyz': { target: 'http://127.0.0.1:8001', changeOrigin: true },
      '/metrics': { target: 'http://127.0.0.1:8001', changeOrigin: true },
      '/docs': { target: 'http://127.0.0.1:8001', changeOrigin: true },
      '/openapi.json': { target: 'http://127.0.0.1:8001', changeOrigin: true },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    css: false,
  },
})
