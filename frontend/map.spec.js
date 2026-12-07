// The map page.
//
// It is a separate document from the application, with its own script and
// its own data, so nothing else in this suite covers it.
const { test, expect } = require('./helpers');

/** Open the map and wait for the projection to arrive. */
async function openMap(page) {
  await page.goto('/map', { waitUntil: 'domcontentloaded' });
  // The first build takes seconds even in demo mode; the list count is
  // rendered only once the payload is in.
  await page.waitForFunction(() => {
    const count = document.getElementById('list-count');
    return count && /篇/.test(count.textContent) && !/^—/.test(count.textContent.trim());
  }, { timeout: 90_000 });
  return page;
}

test.describe('库总览', () => {
  test('画出散点图，并给出分区', async ({ page }) => {
    await openMap(page);
    await expect(page.locator('#canvas')).toBeVisible();
    const rows = page.locator('.legend-row');
    expect(await rows.count(), '应当有分区').toBeGreaterThan(0);
    await expect(page.locator('#list-count')).toContainText('篇');
  });

  test('诊断默认折叠，但提示的条数看得见', async ({ page }) => {
    await openMap(page);
    const panel = page.locator('#quality-panel');
    await expect(panel).toBeVisible();
    // Folded, because opening it shortens the canvas and the view was fitted
    // to the taller one.
    expect(await panel.evaluate(node => node.open)).toBe(false);
    await expect(panel.locator('summary')).toContainText('计算详情与提示');
  });

  test('点图例筛出这个分区，再点清空', async ({ page }) => {
    await openMap(page);
    const before = await page.locator('#list-count').textContent();
    const row = page.locator('.legend-row[data-row-cluster]').first();
    const cluster = await row.getAttribute('data-row-cluster');

    await row.click();
    await expect(page.locator('#list-count')).toContainText('已筛选');
    expect(await page.locator('#filter-cluster').inputValue()).toBe(cluster);
    await expect(page.locator('.legend-row.active')).toHaveCount(1);

    const filtered = await page.locator('#list-count').textContent();
    expect(filtered, '筛选之后应当比全部少').not.toBe(before);

    await page.locator('.legend-row[data-row-cluster]').first().click();
    await expect(page.locator('#list-count')).not.toContainText('已筛选');
    await expect(page.locator('.legend-row.active')).toHaveCount(0);
  });

  test('双击改名不会把筛选也点开', async ({ page }) => {
    await openMap(page);
    const row = () => page.locator('.legend-row[data-row-cluster]').first();
    await row().click();
    await expect(page.locator('#list-count')).toContainText('已筛选');

    // A double click fires two clicks first, so a plain handler would toggle
    // the filter twice and land where it started.
    await row().dblclick();
    await expect(page.locator('#list-count')).toContainText('已筛选');
  });

  test('地图和列表都在同一页上，且地图更宽', async ({ page }) => {
    await openMap(page);
    const widths = await page.evaluate(() => {
      const layout = document.querySelector('.layout');
      return [...layout.children].map(child => Math.round(child.getBoundingClientRect().width));
    });
    expect(widths[0], '地图应当占更宽的一栏').toBeGreaterThan(widths[1]);
  });

  test('顶部有材料范围入口', async ({ page }) => {
    await openMap(page);
    await expect(page.locator('#choose-corpus')).toBeVisible();
    await expect(page.locator('#corpus-label')).toHaveText(/全库/);
  });

  test('一页只读，不改 Zotero', async ({ page }) => {
    await openMap(page);
    await expect(page.locator('body')).toContainText('本页只读，不写索引');
  });
});
