// The branches of an exploration.
//
// A branch is a line of exploration: a node it came from, what it is
// pursuing, and which nodes belong to it. It is the part of an
// exploration that a list of nodes throws away — "and then I went a
// different way".
const { test, expect } = require('./helpers');

async function makeSession(request, nodes, edges) {
  const token = (await (await request.get('/api/bootstrap')).json()).token;
  const session = await request.post('/api/bridge-sessions', {
    headers: { 'X-Paper-Token': token },
    data: { seeds: ['DEMO0001'], blank: true, title: '分支自检' },
  });
  const created = await session.json();
  await request.patch(`/api/bridge-sessions/${created.id}`, {
    headers: { 'X-Paper-Token': token },
    data: { nodes, edges },
  });
  return { token, id: created.id };
}

const NODES = [
  { id: 'n1', label: '叙事视角', type: 'concept' },
  { id: 'n2', label: '认知诗学', type: 'theory' },
];

test.describe('探索的分支', () => {
  test('还没有分支时，说清分支是什么', async ({ app, request, cleanSessions }) => {
    const { id } = await makeSession(request, NODES, []);
    await app.ready('#bridges?session=' + id);
    const panel = app.page.locator('#bridge-branches');
    await expect(panel).toBeVisible();
    await expect(panel).toContainText('还没有分支');
    await expect(panel).toContainText('另一条线');
  });

  test('开分支的按钮在选节点之前是禁用的', async ({ app, request, cleanSessions }) => {
    await makeSession(request, NODES, []);
    await app.ready('#bridges');
    const button = app.page.locator('#bridge-new-branch');
    await expect(button).toBeDisabled();
  });

  test('点一个节点就能开分支', async ({ app, request, cleanSessions }) => {
    const { id } = await makeSession(request, NODES, []);
    await app.ready('#bridges?session=' + id);

    // The node is chosen on the graph.
    await app.page.locator('.graph-node-group').first().click();
    const button = app.page.locator('#bridge-new-branch');
    await expect(button).toBeEnabled();

    app.page.once('dialog', dialog => dialog.accept('另一条路'));
    await button.click();
    await expect(app.page.locator('.branch')).toHaveCount(1);
    await expect(app.page.locator('.branch')).toContainText('另一条路');
    // And it says where it came from.
    await expect(app.page.locator('.branch-from')).toContainText('叙事视角');
  });

  test('分支被存下来了', async ({ app, request, cleanSessions }) => {
    const { token, id } = await makeSession(request, NODES, []);
    await app.ready('#bridges?session=' + id);
    await app.page.locator('.graph-node-group').first().click();
    app.page.once('dialog', dialog => dialog.accept('存下来的分支'));
    await app.page.locator('#bridge-new-branch').click();
    await expect(app.page.locator('.branch')).toHaveCount(1);

    const detail = await (await request.get(`/api/bridge-sessions/${id}`, {
      headers: { 'X-Paper-Token': token },
    })).json();
    expect(detail.branches).toHaveLength(1);
    expect(detail.branches[0].title).toBe('存下来的分支');
    expect(detail.branches[0].from).toBe('n1');
  });
});
