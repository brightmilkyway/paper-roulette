// The corpus layer as the interface uses it.
//
// Most of this round's bugs were here — a collection that meant two
// different sets of papers, a preview that was capped at 200 and then used
// as the material itself, a refresh that changed nothing — so these tests
// are about the material actually being the material, not about pages
// rendering.
const { test, expect, makeCorpus, removeCorpus, ALL_PAPERS } = require('./helpers');

test.describe('研究集合页面', () => {
  test('没有集合时说清怎么建一个', async ({ app }) => {
    await app.ready('#corpora');
    await expect(app.page.locator('.page-intro h1')).toContainText('研究集合');
    // Two ways in are named, because the picker is where collections are
    // usually made and this page would otherwise be a dead end.
    const empty = app.page.locator('#studio-body');
    if ((await app.page.locator('.studio-item').count()) === 0) {
      await expect(empty).toContainText('还没有研究集合');
    }
  });

  test('列出的集合点开有来源贡献与材料完整度', async ({ app, request }) => {
    const { token, id } = await makeCorpus(request, {
      name: '自检：来源与完整度',
      description: '前端测试建的研究集合。',
      sources: [ALL_PAPERS],
    });
    try {
      await app.ready('#corpora');
      const item = app.page.locator(`[data-corpus="${id}"]`);
      await expect(item).toBeVisible();
      await item.click();

      const detail = app.page.locator('#studio-detail');
      await expect(detail).toContainText('来源贡献');
      await expect(detail).toContainText('材料完整度');
      // The source table names the source and its counts.
      await expect(detail).toContainText('全库');
      // Capabilities are named for a person, not for the API.
      await expect(detail).toContainText('全文');
      await expect(detail).not.toContainText('journal_name');
      await expect(detail).not.toContainText('abstract_text');
    } finally {
      await removeCorpus(request, token, id);
    }
  });

  test('快照不能刷新，并且说明为什么', async ({ app, request }) => {
    const { token, id } = await makeCorpus(request, {
      name: '自检：快照',
      membership_mode: 'snapshot',
      sources: [ALL_PAPERS],
    });
    try {
      await app.ready('#corpora');
      await app.page.locator(`[data-corpus="${id}"]`).click();
      await expect(app.page.locator('#studio-refresh')).toBeDisabled();
      await expect(app.page.locator('#studio-detail')).toContainText('snapshot');
    } finally {
      await removeCorpus(request, token, id);
    }
  });

  test('动态集合可以刷新，成员不变就不升版本', async ({ app, request }) => {
    const { token, id } = await makeCorpus(request, {
      name: '自检：动态',
      membership_mode: 'live',
      sources: [ALL_PAPERS],
    });
    try {
      await app.ready('#corpora');
      await app.page.locator(`[data-corpus="${id}"]`).click();
      const refresh = app.page.locator('#studio-refresh');
      await expect(refresh).toBeEnabled();
      await expect(app.page.locator('#studio-detail')).toContainText('v1');

      await refresh.click();
      // Nothing about the library changed, so the version stays and the
      // interface says so rather than reporting a change that did not happen.
      await expect(app.page.locator('#studio-detail')).toContainText('v1');
    } finally {
      await removeCorpus(request, token, id);
    }
  });

  test('改名之后列表跟着变', async ({ app, request }) => {
    const { token, id } = await makeCorpus(request, { name: '自检：旧名', sources: [ALL_PAPERS] });
    try {
      await app.ready('#corpora');
      // Located by id, because a name may appear in more than one row.
      await app.page.locator(`[data-corpus="${id}"]`).click();

      await app.page.locator('#studio-edit').click();
      await expect(app.page.locator('#studio-name')).toHaveValue('自检：旧名');
      await app.page.locator('#studio-name').fill('自检：新名');
      await app.page.locator('#studio-description').fill('换了个说明。');
      await app.page.locator('#studio-save').click();

      await expect(app.page.locator(`[data-corpus="${id}"]`)).toContainText('自检：新名');
    } finally {
      await removeCorpus(request, token, id);
    }
  });

  test('改名是页内表单，不是两个弹窗', async ({ app, request }) => {
    const { token, id } = await makeCorpus(request, { name: '自检：表单', sources: [ALL_PAPERS] });
    try {
      await app.ready('#corpora');
      await app.page.locator(`[data-corpus="${id}"]`).click();
      // A native dialog would need an answer and would block the page.
      let dialogSeen = false;
      app.page.on('dialog', dialog => { dialogSeen = true; dialog.dismiss(); });
      await app.page.locator('#studio-edit').click();
      await expect(app.page.locator('#studio-name')).toBeVisible();
      await expect(app.page.locator('#studio-description')).toBeVisible();
      expect(dialogSeen, '不该弹原生对话框').toBe(false);
    } finally {
      await removeCorpus(request, token, id);
    }
  });
});

test.describe('批量速刷的材料入口', () => {
  test('四个入口，其中一个是用研究集合', async ({ app }) => {
    await app.ready('#batch');
    const tabs = app.page.locator('[data-batchmode]');
    await expect(tabs).toHaveCount(4);
    await expect(tabs).toHaveText(['订阅期刊速刷', '在库文献速刷', '自定义速刷', '用研究集合']);
  });

  test('选一个集合，它的成员成为这次一起读的文献', async ({ app, request }) => {
    const { token, id, corpus } = await makeCorpus(request, {
      name: '自检：一起读',
      sources: [ALL_PAPERS],
    });
    try {
      await app.ready('#batch');
      await app.page.locator('[data-batchmode="corpus"]').click();
      const select = app.page.locator('#corpus-select');
      await expect(select).toBeVisible();
      await expect(select).toContainText('自检：一起读');
      await expect(app.page.locator('#corpus-note')).toContainText('篇');
      // A corpus bigger than one batch says so rather than silently
      // reviewing the first thirty.
      if (corpus.member_count > 30) {
        await expect(app.page.locator('#corpus-note')).toContainText('30');
      }
    } finally {
      await removeCorpus(request, token, id);
    }
  });
});

test.describe('素材贯通', () => {
  test('词云可以用一个集合取词', async ({ app, request }) => {
    const { token, id } = await makeCorpus(request, { name: '自检：取词', sources: [ALL_PAPERS] });
    try {
      const response = await request.get(`/api/words?corpus_id=${id}&limit=10`, {
        headers: { 'X-Paper-Token': token },
      });
      expect(response.ok()).toBe(true);
      const payload = await response.json();
      expect(payload.corpus_id).toBe(id);
      expect(payload.terms.length).toBeGreaterThan(0);
    } finally {
      await removeCorpus(request, token, id);
    }
  });

  test('地图可以只看一个集合', async ({ request }) => {
    const { token, id, corpus } = await makeCorpus(request, {
      name: '自检：地图子集',
      sources: [{ source_type: 'zotero_all', source_id: '', label: '全库' }],
      filters: { year_from: 2100 },
    });
    try {
      const full = await (await request.get('/api/map?k=4&cluster_mode=kmeans', {
        headers: { 'X-Paper-Token': token } })).json();
      const empty = await request.get(`/api/map?k=4&cluster_mode=kmeans&corpus_id=${id}`, {
        headers: { 'X-Paper-Token': token } });
      // A filter that matches nothing must not silently fall back to the
      // whole library.
      if (empty.ok()) {
        const payload = await empty.json();
        expect(payload.points.length).toBeLessThan(full.points.length);
      } else {
        expect(empty.status()).toBeGreaterThanOrEqual(400);
      }
      expect(corpus.member_count).toBe(0);
    } finally {
      await removeCorpus(request, token, id);
    }
  });
});
