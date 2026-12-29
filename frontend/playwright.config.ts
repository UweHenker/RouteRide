import { defineConfig } from '@playwright/test'
import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'

export default defineConfig({
  testDir: './tests/e2e',
  // The backend waits up to 10 s for a locked database file (SQLITE_BUSY_TIMEOUT_S, #232), e.g. while a
  // virus scanner holds it on Windows. Until then a missing answer is no failure, so the tests wait longer.
  // The waits end as soon as the condition holds; a real hang still fails.
  expect: { timeout: 15_000 },
  timeout: 90_000,
  workers: 1, // The local Mock backend intentionally owns a single active session.
  reporter: [['list'], ['html', { open: 'never' }]],
  // Traces of failed tests are uploaded by CI; without them Windows-only failures stay opaque.
  use: { baseURL: 'http://127.0.0.1:5173', trace: 'retain-on-failure' },
  webServer: [
    { command: 'python -m uvicorn routeride.main:app --host 127.0.0.1 --port 8000',
      cwd: '../backend', url: 'http://127.0.0.1:8000/api/v1/health',
      // No test reaches the public OpenStreetMap place service (ADR 0050).
      env: { ROUTERIDE_DATA_DIR: mkdtempSync(path.join(tmpdir(), 'routeride-e2e-')), ROUTERIDE_OVERPASS_URLS: '' } },
    { command: 'npm run dev', url: 'http://127.0.0.1:5173' },
  ],
})
