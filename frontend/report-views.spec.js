// The report views added with schema v2: the profile's evaluation, the
// argument graph, and the comparability judgement.
//
// These are rendered from a report object rather than reached through the
// interface, because producing a real analysis needs an API key. What is worth
// checking here is that the shapes the server produces actually render, and
// that the sentences carrying the guarantees are present — "no total score",
// and "material insufficient" being distinguished from "done badly".
const { test, expect } = require('./helpers');

const REPORT = {
  kind: 'batch',
  title: '多文献横向比较',
  coverage: 'mixed',
  sections: [{ heading: '操作化方式', claims: [
    { text: 'A 用实验，B 用语料。', kind: 'inference', evidence: [] }] }],
  warnings: ['这是一份用于渲染检查的合成报告。'],
  evaluation: {
    profile: 'philosophical_normative',
    skipped: '',
    dimensions: [
      { key: 'premise_reasonableness', name: '前提合理性', verdict: 'partial',
        reason: '前提交代了一部分。', evidence: [] },
      { key: 'logical_coherence', name: '逻辑连贯性', verdict: 'adequate',
        reason: '推理形式成立。', evidence: [] },
      { key: 'counterexample_handling', name: '反例处理', verdict: 'weak',
        reason: '未预见明显反例。', evidence: [] },
      { key: 'normative_justification', name: '规范论证的辩护程度',
        verdict: 'not_applicable', reason: '该论文不做规范主张。', evidence: [] },
    ],
  },
  argument_graph: {
    schema_version: '2.0',
    nodes: [
      { id: 'n001', type: 'claim', kind: 'source', text: '作者主张。',
        attribution: 'author', epistemic_status: 'explicit', evidence: [] },
      { id: 'n002', type: 'evidence', kind: 'source', text: '数据显示。',
        attribution: 'author', epistemic_status: 'explicit', evidence: [] },
    ],
    edges: [{ from: 'n002', to: 'n001', relation: 'supports',
              why: '数据直接支持该主张。', confidence: 0.9 }],
    warnings: [],
  },
  comparability: {
    comparable: true, basis: '两篇研究同一问题。', judged: true, pairs: [],
    note: '其中一篇只有摘要。',
    not_comparable: [{ a: 'A', b: 'C', why: '测量工具不同，不可互证' }],
  },
};

/** Render a report object and open every collapsed section. */
async function render(app, report) {
  await app.ready('#discovery');
  await app.page.evaluate((value) => {
    document.querySelector('#content').innerHTML = reportView(value);
    document.querySelectorAll('#content details').forEach((node) => { node.open = true; });
  }, report);
  return app.page.locator('#content');
}

test.describe('报告的新视图', () => {
  test('按研究类型评价，逐维度给结论与理由', async ({ app }) => {
    const host = await render(app, REPORT);
    const evaluation = host.locator('details.eval');
    await expect(evaluation).toBeVisible();
    await expect(evaluation).toContainText('按研究类型评价');
    await expect(evaluation).toContainText('前提合理性');
    await expect(evaluation).toContainText('部分成立');
    await expect(evaluation).toContainText('前提交代了一部分。');
    // Each dimension gets its own verdict, not one overall figure.
    await expect(evaluation).toContainText('站得住');
    await expect(evaluation).toContainText('偏弱');
  });

  test('不适用与材料不足是两句不同的话', async ({ app }) => {
    const host = await render(app, REPORT);
    const evaluation = host.locator('details.eval');
    await expect(evaluation).toContainText('对该研究类型不适用');
    await expect(evaluation).toContainText('材料不足以判断');
  });

  test('评价里没有总分这种东西', async ({ app }) => {
    const host = await render(app, REPORT);
    await expect(host.locator('details.eval')).toContainText('不给总分');
  });

  test('论证图谱列出关系与它的理由', async ({ app }) => {
    const host = await render(app, REPORT);
    const graph = host.locator('details.graph').first();
    await expect(graph).toContainText('论证图谱');
    await expect(graph).toContainText('2 个节点');
    await expect(graph).toContainText('支持');
    await expect(graph).toContainText('数据直接支持该主张。');
    // The nodes' attribution is stated, because a tool's inference is not the
    // author's words.
    await expect(graph).toContainText('不是作者的原话');
  });

  test('可比性说明哪些对不能放在一起', async ({ app }) => {
    const host = await render(app, REPORT);
    const comparability = host.locator('details.graph').last();
    await expect(comparability).toContainText('可比性');
    await expect(comparability).toContainText('共同基础');
    await expect(comparability).toContainText('测量工具不同，不可互证');
  });

  test('未做可比性判断时说清楚，而不是装作比较过', async ({ app }) => {
    const unjudged = Object.assign({}, REPORT, {
      comparability: { comparable: true, basis: '', judged: false, pairs: [],
                       note: '未做判断。', not_comparable: [] } });
    const host = await render(app, unjudged);
    await expect(host).toContainText('未做判断');
  });

  test('未评价时说明原因', async ({ app }) => {
    const skipped = Object.assign({}, REPORT, {
      evaluation: { profile: '', skipped: '论文类型未判定，未按任何一套判据评价。',
                    dimensions: [] } });
    const host = await render(app, skipped);
    await expect(host).toContainText('未评价');
    await expect(host).toContainText('论文类型未判定');
  });

  test('只看统计量的报告不会让评价区看起来像空结果', async ({ app }) => {
    // A report with no evaluation at all must not render an empty box that
    // reads as "it was judged and there was nothing".
    const without = Object.assign({}, REPORT);
    delete without.evaluation;
    delete without.argument_graph;
    delete without.comparability;
    const host = await render(app, without);
    await expect(host.locator('details.eval')).toHaveCount(0);
    await expect(host.locator('details.graph')).toHaveCount(0);
  });
});
