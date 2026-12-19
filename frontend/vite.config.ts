import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

export default defineConfig(({ command }) => ({
  define: {
    'import.meta.env.VITE_ROUTERIDE_VERSION': JSON.stringify(process.env.VITE_ROUTERIDE_VERSION ||
      (command === 'build' ? `Entwicklungsbuild ${Date.now()}` : 'Entwicklung')),
  },
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: { '/api': { target: 'http://127.0.0.1:8000', ws: true } },
  },
  test: { environment: 'jsdom', setupFiles: './tests/setup.ts', include: ['tests/**/*.test.tsx'] },
}))
