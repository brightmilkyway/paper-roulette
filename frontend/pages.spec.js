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

// --- bringing your own API --------------------------------------------------
//
// The tool borrows DeepSeek Harness credentials by default, which means someone
// who has never installed DSH has no working AI and no way to give it one. The
// settings page is that way, and these tests defend the parts of it that are
// easy to get subtly wrong: filling a box by choosing a service, showing the URL
// the tool will actually request, and reporting *why* a connection failed.

test('设置页能选服务并预填地址', async ({ app }) => {
  await app.ready('#settings');
  const picker = app.page.locator('#provider-pick');
  await expect(picker).toBeVisible();
  await picker.selectOption('deepseek');
  await expect(app.page.locator('[data-setting="ai.base_url"]'))
    .toHaveValue(/api\.deepseek\.com/);
  // And the note explains the choice rather than leaving it bare.
  await expect(app.page.locator('#provider-note')).not.toBeEmpty();
});

test('预填不会覆盖用户自己填的地址', async ({ app }) => {
  // Re-picking a service is a way to see what to type, not a way to lose what
  // is already there. Measured against New API's `nextTaskPluginBaseUrl`, which
  // keeps a value the user has edited.
  await app.ready('#settings');
  const base = app.page.locator('[data-setting="ai.base_url"]');
  await base.fill('https://my-own-gateway.example/v1');
  await app.page.locator('#provider-pick').selectOption('openai');
  await expect(base).toHaveValue('https://my-own-gateway.example/v1');
});

test('地址栏下面显示最终会请求哪个 URL', async ({ app }) => {
  // A wrong URL is the most likely way someone's own key fails, and the answer
  // is a 404 that explains nothing. The path rule has to guess (some services
  // want /v1, some carry their own version segment), so the guess is shown.
  await app.ready('#settings');
  const base = app.page.locator('[data-setting="ai.base_url"]');
  await base.fill('https://open.bigmodel.cn/api/paas/v4');
  await base.blur();
  await expect(app.page.locator('#endpoint-preview'))
    .toContainText('chat/completions');
  // The gateway's own version segment is kept, not replaced with /v1.
  await expect(app.page.locator('#endpoint-preview'))
    .toContainText('api/paas/v4/chat/completions');
});

test('测试连接与拉取模型列表是两个按钮', async ({ app }) => {
  // They answer different questions. `/models` proves the address and the key;
  // only a chat call proves the model name, which the user types by hand here.
  // Merging them gives "connected" for a configuration that cannot analyse.
  await app.ready('#settings');
  await expect(app.page.locator('#test-settings')).toBeVisible();
  await expect(app.page.locator('#fetch-models')).toBeVisible();
});

test('有「测量可用输入长度」这个按钮，且不假装测过', async ({ app }) => {
  // The measurement costs real calls on the user's own account, so in demo mode
  // it must say it did not measure rather than reporting a number.
  await app.ready('#settings');
  const probe = app.page.locator('#probe-context');
  await expect(probe).toBeVisible();
  // It asks before spending anything.
  app.page.once('dialog', dialog => dialog.accept());
  await probe.click();
  const box = app.page.locator('#probe-result');
  await expect(box).not.toContainText('正在逐档测量…', { timeout: 20_000 });
  await expect(box).toContainText(/演示模式|没有测到|实测/);
});

test('读取模型列表：拿到就可选，拿不到就说可以手填', async ({ app }) => {
  // Two honest outcomes, because `/models` is part of the OpenAI surface but
  // several compatible gateways do not implement it:
  //   - it answers: the names become clickable, and clicking one fills the box;
  //   - it does not: the box says so and tells the reader to type the name.
  // What must never happen is the box sitting on "正在读取…" or claiming there
  // are no models, which is a different and false statement.
  await app.ready('#settings');
  await app.page.locator('#fetch-models').click();
  const box = app.page.locator('#model-list');
  // The endpoint has a 15 s budget, so this can take a while in demo mode.
  await expect(box).not.toContainText('正在读取…', { timeout: 30_000 });
  await expect(box).not.toBeEmpty();

  const chips = box.locator('button.chip');
  if (await chips.count() > 0) {
    // It answered. Clicking a name must put it in the model box.
    const first = await chips.first().textContent();
    await chips.first().click();
    await expect(app.page.locator('[data-setting="ai.model"]')).toHaveValue(first);
  } else {
    // It did not answer. The reader must be told they can type it in.
    await expect(box).toContainText(/模型名|列表/);
  }
});
