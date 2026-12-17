import { defineConfig } from '@playwright/test'
import config from './playwright.config'

export default defineConfig({
  ...config,
  testMatch: '**/phone-remote.spec.ts',
  use: { ...config.use, browserName: 'webkit', trace: 'retain-on-failure' },
  outputDir: 'test-results/phone-webkit',
  reporter: [['list'], ['html', { open: 'never', outputFolder: 'playwright-report/phone-webkit' }]],
  webServer: Array.isArray(config.webServer) ? config.webServer.slice(2) : config.webServer,
})
