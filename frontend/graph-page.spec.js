// The graph in the page: drawn, and a dragged node keeps its place.
//
// The layout is checked as numbers in `graph.spec.js`. This is the part
// that only a browser can answer: that the graph is drawn, that a node
// can be dragged, and that where it lands is kept with the session — so
// the arrangement survives a reload.
const { test, expect } = require('./helpers');

const NODES = [
  { id: 'n1', label: '叙事视角', type: 'concept' },
  { id: 'n2', label: '认知诗学', type: 'theory' },
  { id: 'n3', label: '作者身份判断', type: 'question' },
];
const EDGES = [
  { from: 'n1', to: 'n2', type: 'supports' },
  { from: 'n2', to: 'n3', type: 'transfers' },
];

async function makeSession(request) {
  const token = (await (await request.get('/api/bootstrap')).json()).token;
  const session = await request.post('/api/bridge-sessions', {
    headers: { 'X-Paper-Token': token },
    data: { seeds: ['DEMO0001'], blank: true, title: '图谱自检' },
  });
  const created = await session.json();
  await request.patch(`/api/bridge-sessions/${created.id}`, {
    headers: { 'X-Paper-Token': token },
    data: { nodes: NODES, edges: EDGES },
  });
  return { token, id: created.id };
}

test.describe('探索图谱在页面上', () => {
  test('节点与边都画出来，关系可读', async ({ app, request, cleanSessions }) => {
    const { id } = await makeSession(request);
    await app.ready('#bridges?session=' + id);
    const graph = app.page.locator('#bridge-graph');
    await expect(graph.locator('.bridge-graph-svg')).toBeVisible();
    await expect(graph.locator('.graph-node-group')).toHaveCount(3);
    await expect(graph.locator('.graph-edge-line')).toHaveCount(2);
    // The relation is written down: a relation you cannot read is a
    // relation you cannot check.
    const labels = await graph.locator('.graph-edge-text').allTextContents();
    expect(labels.join(' ')).toContain('支持');
    expect(labels.join(' ')).toContain('迁移');
  });

  test('节点可以拖动，位置被记住', async ({ app, request, cleanSessions }) => {
    const { token, id } = await makeSession(request);
    await app.ready('#bridges?session=' + id);
    const node = app.page.locator('.graph-node-group').first();
    const before = await node.getAttribute('transform');
    const box = await node.boundingBox();
    expect(box).toBeTruthy();

    await app.page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
    await app.page.mouse.down();
    await app.page.mouse.move(box.x + box.width / 2 + 80, box.y + box.height / 2 + 40, { steps: 8 });
    await app.page.mouse.up();
    await app.page.waitForTimeout(1200);

    const after = await app.page.locator('.graph-node-group').first().getAttribute('transform');
    expect(after, '拖动之后位置应该变了').not.toBe(before);

    // And the position was kept: the session holds it.
    const detail = await (await request.get(`/api/bridge-sessions/${id}`, {
      headers: { 'X-Paper-Token': token },
    })).json();
    const placed = (detail.nodes || []).filter(node => node.x !== undefined && node.y !== undefined);
    expect(placed.length, '拖动过的节点应当记住了位置').toBeGreaterThan(0);
  });

  test('节点可以被键盘选中', async ({ app, request, cleanSessions }) => {
    const { id } = await makeSession(request);
    await app.ready('#bridges?session=' + id);
    const node = app.page.locator('.graph-node-group').first();
    await node.focus();
    await app.page.keyboard.press('Enter');
    // The reader is told which node it is.
    await expect(app.page.locator('#notice')).toContainText('节点');
  });
});
