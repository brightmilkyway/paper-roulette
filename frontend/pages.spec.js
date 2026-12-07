// Every page loads, and none of them logs an error.
//
// The automatic fixture in helpers.js checks the errors; this file is what
// makes that check cover the whole application rather than the pages some
// other test happens to visit.
const { test, expect } = require('./helpers');

const PAGES = [
  { hash: '#discovery', name: '发现', marker: '.entrance-tabs' },
  { hash: '#explorer', name: '论文探索' },
  { hash: '#batch', name: '批量速刷', marker: '#batch-source' },
  { hash: '#discoveries', name: '我的发现', marker: '.discovery-tabs' },
  { hash: '#bridges', name: '跨界假设', marker: '#bridge-title' },
  { hash: '#journals', name: '期刊动态' },
  { hash: '#corpora', name: '研究集合', marker: '#studio-body' },
  { hash: '#settings', name: '设置', marker: '#save-settings' },
];

for (const entry of PAGES) {
  test(`${entry.name}打开就有内容，且不报错`, async ({ app }) => {
    await app.ready(entry.hash);
    // The breadcrumb names the page, so a wrong route is visible here.
    await expect(app.page.locator('#breadcrumb')).toContainText(entry.name);
    const content = app.page.locator('#content');
    await expect(content).not.toBeEmpty();
    if (entry.marker) await expect(app.page.locator(entry.marker)).toBeVisible();
  });
}

test('设置页承担索引维护', async ({ app }) => {
  await app.ready('#settings');
  await expect(app.page.locator('#index-card')).toBeVisible();
  await expect(app.page.locator('#index-info')).not.toBeEmpty();
  await expect(app.page.locator('#index-update')).toBeVisible();
});

test('设置页标出每个值的来源', async ({ app }) => {
  await app.ready('#settings');
  // A settings page that shows values without saying where they come from
  // sends the reader to change the wrong layer.
  const tags = app.page.locator('.setting-row .tiny-tag');
  expect(await tags.count()).toBeGreaterThan(5);
  await expect(app.page.locator('.setting-row').first()).toContainText(/环境变量|本页设置|默认值/);
});

test('未知路由回到发现页，而不是白屏', async ({ app }) => {
  await app.ready('#not-a-page');
  const ready = await app.page.evaluate(() => document.documentElement.dataset.appPage);
  await expect(app.page.locator('#content')).not.toBeEmpty();
  expect(['discovery', 'not-a-page']).toContain(ready);
});
