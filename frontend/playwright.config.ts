import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests/e2e',
  use: { baseURL: 'http://127.0.0.1:5173' },
  webServer: [
    { command: 'python -m uvicorn routeride.main:app --host 127.0.0.1 --port 8000',
      cwd: '../backend', url: 'http://127.0.0.1:8000/api/v1/health' },
    { command: 'npm run dev', url: 'http://127.0.0.1:5173' },
  ],
})
