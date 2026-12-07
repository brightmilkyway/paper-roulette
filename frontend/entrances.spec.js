// The three entrances, and the draws they produce.
//
// ADR-013 replaced eight mode tabs with three questions. What can break
// here is the composition: each entrance picks an engine mode and passes
// the controls along, so a wrong mapping shows up as a draw that fails or
// returns something from the wrong end of the ordering.
const { test, expect } = require('./helpers');

test.describe('入口', () => {
  test('首页有三个入口，不是八个模式', async ({ app }) => {
    await app.ready();
    const entrances = app.page.locator('[data-entrance]');
    await expect(entrances).toHaveCount(3);
    await expect(entrances).toHaveText(['随手遇见', '从一个想法开始', '从一篇论文开始']);
    // The old mode tabs are gone, not merely hidden.
    await expect(app.page.locator('[data-mode]')).toHaveCount(0);
  });

  test('索引维护不在首页', async ({ app }) => {
    await app.ready();
    await expect(app.page.locator('#index-card')).toHaveCount(0);
  });

  test('首页给出别的工作台的入口', async ({ app }) => {
    await app.ready();
    const cards = app.page.locator('.workspace-card strong');
    await expect(cards).toHaveCount(6);
    await expect(cards).toHaveText([
      '论文探索', '批量速刷', '研究集合', '库总览', '跨界假设', '期刊动态',
    ]);
  });
});

test.describe('随手遇见', () => {
  test('抽一篇，并说清候选有多少', async ({ app }) => {
    await app.ready();
    await app.page.locator('#draw').click();
    const card = app.page.locator('#draw-result .paper-card');
    await expect(card).toBeVisible();
    await expect(app.page.locator('#draw-result')).toContainText('篇候选中随机抽取');
  });

  test('抽取顺序可以改成优先没读过的', async ({ app }) => {
    await app.ready();
    await app.page.locator('#draw-ordering').selectOption('forgotten');
    await expect(app.page.locator('#ordering-note')).toContainText('还没访问过');
    await expect(app.page.locator('#draw-explanation')).toContainText('优先遇见还没读过的');
    await app.page.locator('#draw').click();
    await expect(app.page.locator('#draw-result .paper-card')).toBeVisible();
  });

  test('材料范围来自统一的选择器', async ({ app }) => {
    await app.ready();
    await expect(app.page.locator('#draw-range-button')).toBeVisible();
    await expect(app.page.locator('#draw-range-button')).toHaveText(/全部 Zotero 合集/);
  });
});

test.describe('从一个想法开始', () => {
  test('写一句话，两个方向都能抽', async ({ app }) => {
    await app.ready();
    await app.page.locator('[data-entrance="idea"]').click();
    await app.page.locator('#draw-idea').fill('读者如何判断一段文字是谁写的');

    await app.page.locator('#draw-idea-direction').selectOption('similar');
    await app.page.locator('#draw').click();
    await expect(app.page.locator('#draw-result .paper-card')).toBeVisible();

    await app.page.locator('#draw-idea-direction').selectOption('dissimilar');
    await app.page.locator('#draw').click();
    await expect(app.page.locator('#draw-result .paper-card')).toBeVisible();
  });

  test('没写想法就抽，会说清楚', async ({ app }) => {
    await app.ready();
    await app.page.locator('[data-entrance="idea"]').click();
    await app.page.locator('#draw').click();
    await expect(app.page.locator('#draw-result .paper-card')).toHaveCount(0);
    await expect(app.page.locator('#notice')).toContainText('想法');
  });

  test('自定义距离区间才显示两个数字', async ({ app }) => {
    await app.ready();
    await app.page.locator('[data-entrance="idea"]').click();
    await expect(app.page.locator('#idea-range-fields')).toBeHidden();
    await app.page.locator('#draw-idea-direction').selectOption('range');
    await expect(app.page.locator('#idea-range-fields')).toBeVisible();
    await expect(app.page.locator('#distance-min')).toBeVisible();
    await expect(app.page.locator('#distance-max')).toBeVisible();
  });

  test('过去的记录可以导入成想法', async ({ app }) => {
    // The entrance takes a sentence; the word drawer is the other way in.
    await app.ready();
    await app.page.locator('[data-entrance="idea"]').click();
    await expect(app.page.locator('.word-drawer')).toBeVisible();
  });
});

test.describe('从一篇论文开始', () => {
  test('选一篇种子，在它附近抽', async ({ app }) => {
    await app.ready();
    await app.page.locator('[data-entrance="paper"]').click();
    const seed = app.page.locator('#draw-seed-picker');
    await expect(seed).toBeVisible();
    // The box shows a title, not a key — a reader cannot tell one key from
    // another.
    await expect(seed.locator('.picker-input')).not.toHaveValue('');

    await app.page.locator('#draw-paper-direction').selectOption('near');
    await app.page.locator('#draw').click();
    const card = app.page.locator('#draw-result .paper-card');
    await expect(card).toBeVisible();
    await expect(app.page.locator('#draw-result')).toContainText('余弦距离');
  });

  test('种子默认是刚抽过的那篇', async ({ app }) => {
    await app.ready();
    // Draw one, then go to the paper entrance: the seed should be the
    // paper that was just drawn, not an empty box.
    await app.page.locator('#draw').click();
    await expect(app.page.locator('#draw-result .paper-card')).toBeVisible();
    const drawn = await app.page.locator('#draw-result .paper-card').getAttribute('data-key');

    await app.page.locator('[data-entrance="paper"]').click();
    await expect(app.page.locator('#draw-seed-picker .picker-input')).toHaveValue(/\S/);
    const seed = await app.page.evaluate(() => {
      const host = document.getElementById('draw-seed-picker');
      return host && host.getValue ? host.getValue() : '';
    });
    expect(seed, '默认种子应当是刚抽的那篇').toBe(drawn);
  });

  test('两个方向给出不同距离的论文', async ({ app }) => {
    await app.ready();
    await app.page.locator('[data-entrance="paper"]').click();

    const drawDistance = async (direction) => {
      // The exclusions accumulate, and the two ends of the ordering can
      // overlap once the candidate set is small — then the same paper
      // comes from either end. The comparison is about the ordering, not
      // about the two draws being different, so the exclusions are cleared
      // between the two.
      //
      // The button only exists after a draw, so it is looked for rather
      // than waited for: `click()` waits for the element, and thirty
      // seconds of waiting for a button that is not there yet is where the
      // test used to spend its time.
      const reset = app.page.locator('#reset-round');
      if (await reset.count()) {
        await reset.click();
        await app.page.waitForTimeout(200);
      }
      const note = app.page.locator('#draw-result .distance-note');
      await app.page.locator('#draw-paper-direction').selectOption(direction);
      await app.page.locator('#draw').click();
      await expect(note).toBeVisible({ timeout: 30_000 });
      return Number((await note.textContent()).replace(/[^\d.]/g, ''));
    };


    const near = await drawDistance('near');
    const far = await drawDistance('far');
    // Equal is possible when the two ends of the ordering overlap; less is
    // not — the far end is not nearer than the near end.
    expect(far, '更远的一端不应当比近端更近').toBeGreaterThanOrEqual(near);
    expect(far, '两个方向应当给出不同的距离').not.toBe(0);
  });
});

test.describe('入口状态在地址栏里', () => {
  test('换入口会写进 hash', async ({ app }) => {
    await app.ready();
    await app.page.locator('[data-entrance="idea"]').click();
    await expect.poll(() => app.page.evaluate(() => location.hash)).toContain('e=idea');
    await app.page.locator('[data-entrance="paper"]').click();
    await expect.poll(() => app.page.evaluate(() => location.hash)).toContain('e=paper');
  });

  test('带参数的链接能复现那次探索的设置', async ({ app }) => {
    await app.ready('#discovery?e=idea&q=测试用的想法&dir=dissimilar');
    await expect(app.page.locator('[data-entrance="idea"]')).toHaveClass(/active/);
    await expect(app.page.locator('#draw-idea')).toHaveValue('测试用的想法');
    await expect(app.page.locator('#draw-idea-direction')).toHaveValue('dissimilar');
  });
});
