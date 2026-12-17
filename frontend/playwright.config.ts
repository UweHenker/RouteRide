import { defineConfig } from '@playwright/test'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'

export default defineConfig({
  testDir: './tests/e2e',
  workers: 1, // The local Mock backend intentionally owns a single active session.
  reporter: [['list'], ['html', { open: 'never' }]],
  // Traces of failed tests are uploaded by CI; without them Windows-only failures stay opaque.
  use: { baseURL: 'http://127.0.0.1:5173', trace: 'retain-on-failure' },
  webServer: [
    { command: 'python -m uvicorn routeride.main:app --host 127.0.0.1 --port 8000',
      cwd: '../backend', url: 'http://127.0.0.1:8000/api/v1/health',
      env: { ROUTERIDE_DATA_DIR: mkdtempSync(path.join(tmpdir(), 'routeride-e2e-')) } },
    { command: 'npm run dev', url: 'http://127.0.0.1:5173' },
    { command: 'npm run build && python ../backend/tests/lan_server.py',
      url: 'https://127.0.0.1:8443/api/v1/health', ignoreHTTPSErrors: true },
  ],
})
