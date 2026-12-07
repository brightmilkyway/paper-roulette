// The interface tests run against the application in demo mode.
//
// Demo mode is what makes these possible in CI: the papers are synthetic,
// the map's projection is generated rather than computed, and nothing needs
// Zotero or the semantic index. So a test run is a few seconds rather than
// minutes, and it works on a machine that has never seen this library.
//
// The tests drive a real browser against a real server — the same uvicorn
// the start script runs — because the failures worth catching here live in
// the wiring between the two, which a mock would replace with something
// that always agrees.
const { defineConfig } = require('@playwright/test');
const path = require('path');

const PORT = 3299;
// The demo store and the demo library are written here, not into
// runtime-data: a test run must not leave anything behind that the next
// one can read, and it must never touch a real library.
const DATA = path.join(__dirname, '.playwright-data');

module.exports = defineConfig({
  testDir: './frontend',
  // The first map build in demo mode is quick, but the page still waits for
  // it, and a cold start of the application takes a few seconds.
  timeout: 90_000,
  expect: { timeout: 15_000 },
  // One server and one store, so the tests run in order rather than
  // competing over the same round of exclusions.
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['list'], ['github']] : [['list']],
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    locale: 'zh-CN',
  },
  webServer: {
    command: `python -m uvicorn paper_roulette.app:app --host 127.0.0.1 --port ${PORT}`,
    url: `http://127.0.0.1:${PORT}/api/bootstrap`,
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
    env: {
      ...process.env,
      PAPER_ROULETTE_DEMO: '1',
      PAPER_ROULETTE_DATA_DIR: DATA,
      PAPER_ROULETTE_ZOTERO_DATA_DIR: path.join(DATA, 'no-zotero-here'),
      PAPER_ROULETTE_SEMANTIC_CONFIG: path.join(DATA, 'no-config.json'),
      PYTHONUTF8: '1',
      PYTHONIOENCODING: 'utf-8',
    },
  },
});
