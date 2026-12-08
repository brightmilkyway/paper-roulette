// The Challenge stage in the interface.
//
// The point of the stage is that a transfer nobody tried to break is a
// hope, not a finding. So the interface has to make challenging one
// ordinary — a button on the suggestion — and it has to show what came
// back, including the findings that refute it.
const { test, expect } = require('./helpers');

test.describe('跨界假设的检验', () => {
  test('建议上有检验按钮', async ({ app, request, cleanSessions }) => {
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

    await app.ready('#bridges?session=' + created.id);
    const card = app.page.locator('.suggestion-card').first();
    await expect(card).toBeVisible();
    // The button is there whether or not the suggestion has been
    // challenged — challenging one is not a one-off action.
    await expect(card.locator('[data-challenge-suggestion]')).toBeVisible();
  });

  test('没被检验过的建议说它没被检验过', async ({ app, request, cleanSessions }) => {
    const token = (await (await request.get('/api/bootstrap')).json()).token;
    const session = await request.post('/api/bridge-sessions', {
      headers: { 'X-Paper-Token': token },
      data: { seeds: ['DEMO0001'] },
    });
    const created = await session.json();
    await request.post('/api/bridge-suggestions', {
      headers: { 'X-Paper-Token': token },
      data: {
        session_id: created.id, kind: 'method_transfer', title: '还没检验过的一条',
        detail: '细节', source_refs: ['DEMO0001'], target_refs: ['DEMO0002'],
      },
    });
    await app.ready('#bridges?session=' + created.id);
    const card = app.page.locator('.suggestion-card', { hasText: '还没检验过的一条' });
    await expect(card).toContainText('还没有被检验过');
  });

  test('检验之后，判词与发现都在建议里', async ({ app, request, cleanSessions }) => {
    const token = (await (await request.get('/api/bootstrap')).json()).token;
    const session = await request.post('/api/bridge-sessions', {
      headers: { 'X-Paper-Token': token },
      data: { seeds: ['DEMO0001'] },
    });
    const created = await session.json();
    const suggestion = await (await request.post('/api/bridge-suggestions', {
      headers: { 'X-Paper-Token': token },
      data: {
        session_id: created.id, kind: 'method_transfer', title: '一条建议',
        detail: '细节', source_refs: ['DEMO0001'], target_refs: ['DEMO0002'],
      },
    })).json();

    // Put it through the challenge.
    const started = await request.post(`/api/bridge-suggestions/${suggestion.id}/challenge`, {
      headers: { 'X-Paper-Token': token },
      data: { count: 2 },
    });
    expect(started.status(), await started.text()).toBe(200);
    const jobId = (await started.json()).job_id;
    // The challenge reads the full text of the papers it
    // challenges against, so it takes longer than the twenty
    // seconds the other waiters allow.
    let job = null;
    for (let i = 0; i < 300; i += 1) {
      job = await (await request.get(`/api/jobs/${jobId}`)).json();
      if (['completed', 'failed', 'partial'].includes(job.status)) break;
      await new Promise(resolve => setTimeout(resolve, 200));
    }
    expect(job.status, '检验任务应当完成').toBe('completed');

    await app.ready('#bridges?session=' + created.id);
    const card = app.page.locator('.suggestion-card').first();
    await expect(card).toBeVisible();
    // The outcome is a verdict, not a number.
    await expect(card.locator('.challenge-outcome')).toBeVisible();
    await expect(card).toContainText('成立，但比原先窄');
  });

  test('没有引文的发现标为未证实', async ({ app, request, cleanSessions }) => {
    const token = (await (await request.get('/api/bootstrap')).json()).token;
    const session = await request.post('/api/bridge-sessions', {
      headers: { 'X-Paper-Token': token },
      data: { seeds: ['DEMO0001'] },
    });
    const created = await session.json();
    const suggestion = await (await request.post('/api/bridge-suggestions', {
      headers: { 'X-Paper-Token': token },
      data: {
        session_id: created.id, kind: 'method_transfer', title: '一条建议',
        source_refs: ['DEMO0001'], target_refs: ['DEMO0002'],
      },
    })).json();

    const started = await request.post(`/api/bridge-suggestions/${suggestion.id}/challenge`, {
      headers: { 'X-Paper-Token': token },
      data: { count: 2 },
    });
    const jobId = (await started.json()).job_id;
    for (let i = 0; i < 100; i += 1) {
      const job = await (await request.get(`/api/jobs/${jobId}`)).json();
      if (['completed', 'failed', 'partial'].includes(job.status)) break;
      await new Promise(resolve => setTimeout(resolve, 200));
    }

    const detail = await (await request.get(`/api/bridge-sessions/${created.id}`)).json();
    const findings = detail.suggestions[0].findings || [];
    expect(findings.length, '检验应该有发现').toBeGreaterThan(0);

    await app.ready('#bridges?session=' + created.id);
    const card = app.page.locator('.suggestion-card').first();
    await expect(card.locator('.finding')).toHaveCount(findings.length);
    // A finding that could not show a passage says so next to itself.
    const unproven = card.locator('.finding-unproven');
    const established = card.locator('.finding.established');
    expect(await unproven.count() + await established.count()).toBe(findings.length);
  });
});
