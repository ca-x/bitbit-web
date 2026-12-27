import { defineConfig } from '@playwright/test';

const baseURL = 'http://127.0.0.1:4788';

export default defineConfig({
  testDir: 'tests',
  testMatch: '**/*.spec.mjs',
  use: {
    baseURL,
    browserName: 'chromium',
    launchOptions: { executablePath: process.env.CHROMIUM_PATH },
  },
  webServer: {
    command: 'npm run preview -- --host 127.0.0.1 --port 4788 --ignore-lock',
    url: baseURL + '/bitbit-web/',
  },
});
