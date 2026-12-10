/* Screenshots of every screen, to compare against before and after a change to the look (npm run test:screens).

   It starts its own API on a fresh database with the demo project and its own interface, on ports apart from the ones of
   `python scripts/dev.py` (8000, 5173), so a copy that is running is not disturbed. Reference screenshots are kept per
   operating system (fonts are drawn differently): e2e/screens.spec.ts-snapshots/*-win32.png, *-linux.png.
   After a change that is meant to change the look: npm run test:screens -- --update-snapshots, and look at the diff. */
import { defineConfig, devices } from '@playwright/test';
import { existsSync, mkdirSync, rmSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const API_PORT = 8010;
const UI_PORT = 5190;
const BACKEND = resolve(HERE, '../backend');
const WORK = resolve(HERE, '.screens');
const DB = join(WORK, 'mip.db');

const venvPython = join(BACKEND, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
const python = process.env.MIP_PYTHON ?? (existsSync(venvPython) ? venvPython : 'python3');

// The config is read again by every worker; only the main process starts the servers, so only it starts from scratch.
if (!process.env.TEST_WORKER_INDEX) {
  rmSync(WORK, { recursive: true, force: true });
  mkdirSync(WORK, { recursive: true });
}

export default defineConfig({
  testDir: 'e2e',
  outputDir: join(WORK, 'results'),
  snapshotPathTemplate: '{testDir}/{testFileName}-snapshots/{arg}-{platform}{ext}',
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never', outputFolder: join(WORK, 'report') }]] : 'list',
  expect: { toHaveScreenshot: { animations: 'disabled', caret: 'hide', maxDiffPixelRatio: 0 } },
  use: {
    ...devices['Desktop Chrome'],
    channel: 'chromium',  // the full browser in its headless mode, the same one everywhere (not the separate headless shell)
    baseURL: `http://127.0.0.1:${UI_PORT}`,
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 1,
    locale: 'en-US',
    timezoneId: 'UTC',
  },
  webServer: [
    {
      command: `"${python}" -m uvicorn mip.main:app --host 127.0.0.1 --port ${API_PORT}`,
      cwd: BACKEND,
      url: `http://127.0.0.1:${API_PORT}/health`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        MIP_DATABASE_URL: `sqlite:///${DB.replace(/\\/g, '/')}`,
        MIP_WORKDIR: join(WORK, 'work'),
        MIP_SEED_DEMO: 'true',
        MIP_ENABLE_DEMO: 'true',
        MIP_ALLOW_LOCAL_PATHS: 'true',
        MIP_LOG_FORMAT: 'text',
        MIP_LOG_LEVEL: 'WARNING',
        MIP_AI_PROVIDER: 'heuristic',
      },
    },
    {
      command: `npx vite --host 127.0.0.1 --port ${UI_PORT} --strictPort --bypass-lock`,  // a dev copy may be running
      url: `http://127.0.0.1:${UI_PORT}`,
      reuseExistingServer: false,
      timeout: 60_000,
      env: { MIP_API_URL: `http://127.0.0.1:${API_PORT}` },
    },
  ],
});
