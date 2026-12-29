import {defineConfig} from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  workers: 1,
  timeout: 60000,
  projects: [{name: 'chromium', use: {browserName: 'chromium'}}],
  use: {
    baseURL: 'http://127.0.0.1:8128',
    viewport: {width: 390, height: 844},
    trace: 'off',
  },
  reporter: 'list',
});
