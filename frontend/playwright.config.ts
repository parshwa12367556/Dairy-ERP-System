import { defineConfig } from '@playwright/test'
export default defineConfig({
  testDir: 'e2e', workers: 1, timeout: 30_000,
  use: { baseURL: process.env.ERP_E2E_BASE_URL ?? 'https://127.0.0.1:5173', ignoreHTTPSErrors: true, actionTimeout: 12_000, channel: 'msedge' },
})
