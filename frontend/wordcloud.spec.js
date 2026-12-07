// The word cloud.
//
// It is a third-party library laying words out on the page, which makes it
// the part of the interface most likely to break quietly: if the container
// has no height, or the option names drift, it draws nothing and the page
// still looks fine. So these tests check that words exist, that they are
// spread out rather than stacked, and that clicking one works.
const { test, expect } = require('./helpers');

/** Open the idea entrance with the word drawer expanded, and wait for it. */
async function openCloud(app) {
  await app.ready('#discovery?e=idea');
  await app.page.locator('.word-drawer > summary').click();
  await app.cloudReady();
  return app.page.locator('#word-cloud-canvas');
}

test.describe('词汇泡泡', () => {
  test('画出词来，而且不是一行', async ({ app }) => {
    const cloud = await openCloud(app);
    const words = await cloud.locator('span').count();
    expect(words, '词太少了，说明版面没算对').toBeGreaterThan(10);

    // A row of buttons would have one left coordinate and many tops; a cloud
    // has many of both. This is the difference between the old bubble list
    // and an actual cloud, so it is worth asserting.
    const positions = await cloud.locator('span').evaluateAll((nodes) => nodes.map((node) => ({
      left: Math.round(parseFloat(node.style.left) || 0),
      top: Math.round(parseFloat(node.style.top) || 0),
      size: parseFloat(node.style.font) || 0,
    })));
    expect(new Set(positions.map(p => p.left)).size, '横坐标应当分散').toBeGreaterThan(5);
    expect(new Set(positions.map(p => p.top)).size, '纵坐标应当分散').toBeGreaterThan(5);

    // The size carries the count, so the words are not all one size.
    const sizes = new Set(positions.map(p => Math.round(p.size)));
    expect(sizes.size, '字号应当有大小之分').toBeGreaterThan(2);
  });

  test('容器真的有那么高', async ({ app }) => {
    // The library skips any word that does not fit and draws nothing if the
    // box is too short, so a collapsed container looks like an empty cloud.
    const cloud = await openCloud(app);
    const height = await cloud.evaluate(node => node.getBoundingClientRect().height);
    expect(height, '词云容器太矮').toBeGreaterThan(300);
  });

  test('点一个词就选上，再点取消', async ({ app }) => {
    const cloud = await openCloud(app);
    const first = cloud.locator('span').first();
    const term = (await first.textContent()).trim();

    await first.click();
    await expect(app.page.locator('#word-picked')).toContainText(term);
    await expect(cloud.locator('span.picked')).toHaveCount(1);

    // The redraw is scheduled, so the word has to be looked up again after
    // it happens: the element that was clicked is gone by then.
    await app.page.waitForTimeout(400);
    await cloud.locator('span', { hasText: term }).first().click();
    await expect(app.page.locator('#word-picked')).not.toContainText(term);
    await expect(cloud.locator('span.picked')).toHaveCount(0);
  });

  test('选中的词能直接抽一篇', async ({ app }) => {
    const cloud = await openCloud(app);
    await cloud.locator('span').first().click();
    await expect(app.page.locator('#word-picked')).toContainText('×');
    await app.page.locator('#draw').click();
    await expect(app.page.locator('#draw-result .paper-card')).toBeVisible();
  });

  test('重复点击不会把词云叠成好几层', async ({ app }) => {
    // Every redraw used to leave the library's click handler on the
    // container, so the next click ran all of them and each added one more.
    // The symptom was the word count growing: the cloud was drawn again on
    // top of the old one.
    const cloud = await openCloud(app);
    const before = await cloud.locator('span').count();
    for (let i = 0; i < 3; i += 1) {
      await cloud.locator('span').nth(i).click();
      await app.page.waitForTimeout(500);
    }
    await app.cloudReady();
    const after = await cloud.locator('span').count();
    expect(after, '重绘之后词数不该变多').toBeLessThanOrEqual(before);
  });

  test('点过的词标成已选，颜色跟着变', async ({ app }) => {
    const cloud = await openCloud(app);
    const word = cloud.locator('span').first();
    await word.click();
    await expect(cloud.locator('span.picked')).toHaveCount(1);
  });
});
