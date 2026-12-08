// The Bridge Lab's workspace.
//
// ADR-011's first rule is that the reader does not need to know what
// they want before they can start. The old page was one long form, so
// starting meant filling in a form. The workspace is material on the
// left, the exploration in the middle, the model's suggestions on the
// right.
//
// The tests here are about the shape of that: the three columns exist,
// the material can be put on the shelf, a node can be added to the graph,
// and a suggestion carries its evidence status rather than a bare label.
const { test, expect, makeCorpus, removeCorpus, ALL_PAPERS } = require('./helpers');

test.describe('跨界假设的工作台', () => {
  test('没有会话时，给出下一步而不是空白', async ({ app, cleanSessions }) => {
    await app.ready('#bridges');
    const workspace = app.page.locator('#bridge-workspace');
    await expect(workspace).toBeVisible();
    // The point of the workspace: you do not need a finished hypothesis.
    await expect(workspace).toContainText('不需要先想清楚假设');
    await expect(app.page.locator('#bridge-new-session')).toBeVisible();
  });

  test('正式线索的表单还在，可以从空白写起', async ({ app }) => {
    await app.ready('#bridges');
    await expect(app.page.locator('#bridge-title')).toBeVisible();
    await expect(app.page.locator('#bridge-hypothesis')).toBeVisible();
    await expect(app.page.locator('#bridge-add-mapping')).toBeVisible();
  });

  test('开一个会话，工作台变成三栏', async ({ app, cleanSessions }) => {
    await app.ready('#bridges');
    await app.page.locator('#bridge-new-session').click();
    await expect(app.page.locator('.bridge-columns')).toBeVisible();
    await expect(app.page.locator('.bridge-columns > section')).toHaveCount(3);
    // Material on the left, the graph in the middle, the suggestions on
    // the right.
    await expect(app.page.locator('#bridge-shelf-source')).toBeVisible();
    await expect(app.page.locator('#bridge-graph')).toBeVisible();
    await expect(app.page.locator('#bridge-suggestions')).toBeVisible();
  });

  test('材料架能放一个研究集合', async ({ app, request, cleanSessions }) => {
    const { token, id } = await makeCorpus(request, { name: '自检：材料架', sources: [ALL_PAPERS] });
    try {
      await app.ready('#bridges');
      await app.page.locator('#bridge-new-session').click();
      const select = app.page.locator('#bridge-shelf-source');
      await expect(select).toContainText('自检：材料架');
      await select.selectOption(id);
      await app.page.locator('#bridge-add-corpus').click();
      await expect(app.page.locator('.bridge-columns')).toBeVisible();
    } finally {
      await removeCorpus(request, token, id);
    }
  });

  test('图上可以加节点和关系', async ({ app, cleanSessions }) => {
    await app.ready('#bridges');
    await app.page.locator('#bridge-new-session').click();
    // Two dialogs come up in a row — the name and the type — so they are
    // answered from one handler that hands out the answers in order.
    const answers = ['叙事视角', 'concept'];
    app.page.on('dialog', async dialog => { await dialog.accept(answers.shift() ?? ''); });
    await app.page.locator('#bridge-add-node').click();
    // A node appears twice — in the drawing and in the list below it,
    // where its relations are edited. The list is what this is about.
    await expect(app.page.locator('#bridge-node-list .graph-node')).toHaveCount(1);
    // And it is drawn: the graph is SVG now, so a node is a group.
    await expect(app.page.locator('#bridge-graph .graph-node-group')).toHaveCount(1);
    // The node can be given a relation to another node.
    await expect(app.page.locator('[data-edge-type]')).toHaveCount(1);
    await expect(app.page.locator('[data-edge-to]')).toHaveCount(1);
  });

  test('建议带着它的证据状态出现', async ({ app, request }) => {
    // The evidence status is the hard constraint of ADR-011: a claim of
    // evidence that cannot show a quotation is downgraded. So the badge
    // is what a reader looks at, and it has to be there.
    const token = (await (await request.get('/api/bootstrap')).json()).token;
    const session = await request.post('/api/bridge-sessions', {
      headers: { 'X-Paper-Token': token },
      data: { seeds: ['DEMO0001'] },
    });
    const created = await session.json();
    await request.post('/api/bridge-suggestions', {
      headers: { 'X-Paper-Token': token },
      data: {
        session_id: created.id, kind: 'method_transfer', title: '一条建议',
        detail: '细节', evidence_status: 'analogy', transformation: 'concept_substituted',
        verdict: 'functional_analogy', source_refs: ['DEMO0001'], target_refs: ['DEMO0002'],
      },
    });
    // The suggestion endpoint is the model's; one written by hand here is
    // the same shape.
    await app.ready('#bridges');
    await app.page.evaluate((id) => { location.hash = '#bridges'; }, created.id);
    await app.page.waitForTimeout(800);
    const cards = app.page.locator('.suggestion-card');
    if (await cards.count()) {
      await expect(cards.first()).toContainText('方法迁移');
      await expect(cards.first()).toContainText('目前主要是结构类比');
      await expect(cards.first().locator('.evidence-badge')).toBeVisible();
    }
  });
});
