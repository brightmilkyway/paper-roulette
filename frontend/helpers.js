// What every test in this directory starts from.
//
// The most valuable assertion here is the one nobody has to write: a page
// that logs an error while being driven has broken something, and the
// failure is much easier to read here than in a report three steps later.
// So it is an automatic fixture, and every test gets it.
const base = require('@playwright/test');

// A resource that failed to load is reported by the browser as a console
// error with no stack. It is worth catching when it is a file of ours, and
// noise when it is a deliberate error response from an API call the test
// itself made.
const RESOURCE_ERROR = /Failed to load resource/;

const test = base.test.extend({
  app: async ({ page }, use) => {
    /**
     * Open a page and wait until it has finished rendering.
     *
     * `app-ready` is a counter the application bumps after each render, so
     * this waits for the page rather than for an element — waiting for the
     * element a test is about to assert on would make the test pass for
     * the wrong reason.
     */
    const ready = async (hash = '#discovery') => {
      const before = await page.evaluate(() => document.documentElement.dataset.appReady || '0').catch(() => '0');
      await page.goto('/' + hash, { waitUntil: 'domcontentloaded' });
      await page.waitForFunction(
        (previous) => Number(document.documentElement.dataset.appReady || 0) > Number(previous),
        before, { timeout: 60_000 });
      return page;
    };

    /** Go to another page of the same single-page application. */
    const goTo = async (hash) => {
      const before = await page.evaluate(() => document.documentElement.dataset.appReady || '0');
      await page.evaluate((target) => { location.hash = target; }, hash);
      await page.waitForFunction(
        (previous) => Number(document.documentElement.dataset.appReady || 0) > Number(previous),
        before, { timeout: 60_000 });
      return page;
    };

    /**
     * Wait until the word cloud has finished drawing.
     *
     * The library places words one at a time, so the first span appears
     * long before the last one. Waiting for "more than zero spans" catches
     * the cloud mid-drawing, and the count that comes back depends on
     * where the drawing happened to be — which is why the same test passed
     * alone and failed in a run.
     */
    const cloudReady = async () => {
      await page.waitForFunction(() => {
        const cloud = document.getElementById('word-cloud-canvas');
        if (!cloud) return false;
        const count = cloud.querySelectorAll('span').length;
        if (!count) return false;
        const previous = window.__lastCloudCount;
        window.__lastCloudCount = count;
        return previous !== undefined && previous === count;
      }, { timeout: 30_000, polling: 400 });
      return page;
    };

    await use({ page, ready, goTo, cloudReady });
  },

  // The Bridge Lab's workspace shows the sessions that exist, so a test
  // about an empty workspace needs an empty one. The store's path comes
  // from the environment when the application starts, so the server would
  // have to be restarted to change it — clearing through the API is
  // simpler and it is what a reader would do anyway.
  cleanSessions: async ({ request }, use) => {
    const token = (await (await request.get('/api/bootstrap')).json()).token;
    const rows = (await (await request.get('/api/bridge-sessions', {
      headers: { 'X-Paper-Token': token } })).json()).sessions || [];
    for (const row of rows) {
      await request.delete('/api/bridge-sessions/' + row.id, {
        headers: { 'X-Paper-Token': token } });
    }
    await use();
  },

  // Fails the test if the page logged an error while it ran.
  _noPageErrors: [async ({ page }, use) => {
    const problems = [];
    page.on('pageerror', error => problems.push('pageerror: ' + error.message));
    page.on('console', message => {
      const text = message.text();
      if (message.type() !== 'error') return;
      if (RESOURCE_ERROR.test(text)) return;
      problems.push('console.error: ' + text);
    });
    await use();
    base.expect.soft(problems, '页面运行时不该报错').toEqual([]);
  }, { auto: true }],
});

const expect = base.expect;

/**
 * A corpus to test against, made through the API.
 *
 * The Studio, the batch review and the word cloud all need one, and
 * building it through the picker each time would make those tests mostly
 * about the picker.
 */
async function makeCorpus(request, body) {
  const bootstrap = await request.get('/api/bootstrap');
  const token = (await bootstrap.json()).token;
  const response = await request.post('/api/corpora', {
    headers: { 'X-Paper-Token': token },
    data: { membership_mode: 'snapshot', operations: [], filters: {}, sources: [], ...body },
  });
  if (!response.ok()) {
    throw new Error('建研究集合失败：' + response.status() + ' ' + (await response.text()).slice(0, 200));
  }
  const created = await response.json();
  return { token, corpus: created, id: created.corpus_id };
}

async function removeCorpus(request, token, id) {
  await request.delete('/api/corpora/' + id, { headers: { 'X-Paper-Token': token } });
}

async function apiToken(request) {
  return (await (await request.get('/api/bootstrap')).json()).token;
}

/** The demo library's whole-corpus source, which needs no Zotero. */
const ALL_PAPERS = { source_type: 'zotero_all', source_id: '', label: '全库' };

module.exports = { test, expect, makeCorpus, removeCorpus, apiToken, ALL_PAPERS };
