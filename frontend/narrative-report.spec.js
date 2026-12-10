// The report reads as paragraphs, and the claims stay reachable underneath.
//
// The requirement this file defends: prose the reader can read, evidence the
// reader can check, and no way to get one without the other. A report that
// showed only paragraphs would be fluent and unverifiable; one that showed only
// claims is what the narrative layer was built to replace.

const { test, expect } = require('@playwright/test');

const REPORT = {
  title: '一篇论文',
  kind: 'paper',
  coverage: 'fulltext',
  model: 'test',
  warnings: [],
  sections: [
    {
      heading: '论文提出的问题',
      paragraphs: [
        {
          text: '论文从一个具体问题出发：计算情感分析究竟能为文学解读增加什么。'
              + '这个问题决定了后面所有的方法选择，也决定了结论的适用范围。',
          claim_refs: ['s1.c1', 's1.c2'],
        },
      ],
      claims: [
        {
          text: '论文以计算情感分析能否增益文学解读为核心问题。',
          kind: 'source',
          evidence: [{ key: 'ABCD1234', page: 1, quote: 'What can we learn?', verified: true }],
        },
        {
          text: '作者把跨学科合作写进方法主张。',
          kind: 'inference',
          evidence: [],
        },
      ],
    },
    {
      // A section with no paragraphs: it must still render its claims, because
      // verification can reject a section and that section must stay auditable.
      heading: '结构之外的必要核对',
      claims: [
        { text: '这一条没有对应的段落。', kind: 'uncertain', evidence: [] },
      ],
    },
  ],
};

async function openReport(page) {
  await page.addInitScript((report) => {
    window.__report = report;
  }, REPORT);
  await page.goto('/');
  await page.evaluate(() => {
    const host = document.createElement('div');
    host.id = 'report-host';
    document.body.appendChild(host);
    host.innerHTML = reportView(window.__report, '', false);
  });
}

test('报告以段落呈现，而不是论断列表', async ({ page }) => {
  await openReport(page);
  const para = page.locator('.para').first();
  await expect(para).toBeVisible();
  await expect(para).toContainText('计算情感分析究竟能为文学解读增加什么');
});

test('段落可以展开查看它依据的论断', async ({ page }) => {
  await openReport(page);
  const block = page.locator('details.para-block').first();
  await expect(block).toHaveCount(1);
  // Collapsed by default: the reader reads prose first.
  await expect(block).not.toHaveAttribute('open', '');
  await block.locator('summary').click();
  await expect(block).toHaveAttribute('open', '');
  await expect(block.locator('.claim')).toHaveCount(2);
});

test('展开后能看到论断的原文引文', async ({ page }) => {
  await openReport(page);
  await page.locator('details.para-block summary').first().click();
  await expect(page.locator('details.para-block .evidence').first())
    .toContainText('What can we learn?');
});

test('没有段落的章节仍然显示论断，不会因为缺段落而丢内容', async ({ page }) => {
  await openReport(page);
  const sections = page.locator('section.report-section');
  await expect(sections).toHaveCount(2);
  await expect(sections.nth(1)).toContainText('这一条没有对应的段落');
});

test('段落不会隐藏本节的全部论断', async ({ page }) => {
  await openReport(page);
  const all = page.locator('details.section-claims').first();
  await expect(all).toHaveCount(1);
  await expect(all.locator('summary')).toContainText('本节全部论断（2 条）');
});

test('段落文本不是可点击的编辑控件', async ({ page }) => {
  await openReport(page);
  // Prose is prose: no textarea, no contenteditable, nothing that looks editable.
  await expect(page.locator('.para textarea')).toHaveCount(0);
  await expect(page.locator('.para[contenteditable]')).toHaveCount(0);
});

test('段落与论断之间保持显式关联，不是另写一份文本', async ({ page }) => {
  await openReport(page);
  const block = page.locator('details.para-block').first();
  const refs = await block.locator('summary .para-refs').textContent();
  expect(refs).toContain('依据 2 条论断');
});

test('跨文献报告里，带论文前缀的论断引用也能展开', async ({ page }) => {
  // Ids in a cross-paper report are namespaced by paper (`KEY:s1.c1`). The view
  // used to match refs positionally (`s{index+1}.c{k+1}`), which never equals a
  // namespaced id, so every cross-paper paragraph expanded to nothing and the
  // reader lost the way to check it. The claim carries its own id now.
  await page.addInitScript(() => {
    window.__batch = {
      title: '多文献横向比较', kind: 'batch', coverage: 'mixed', model: 't',
      warnings: [],
      sections: [{
        heading: '三篇并不回答同一个问题',
        paragraphs: [{
          text: '三篇文献摆在同一个议题下，却并不回答同一个问题，这一点决定了后面的比较',
          claim_refs: ['P1:s1.c1', 'P2:s1.c1'],
        }],
        claims: [
          { id: 'P1:s1.c1', text: '甲篇的批判对象被限定在经验层面。',
            kind: 'inference', evidence: [] },
          { id: 'P2:s1.c1', text: '乙篇提出一套简单但稳健的方法。',
            kind: 'inference', evidence: [] },
        ],
      }],
    };
  });
  await page.goto('/');
  await page.evaluate(() => {
    const host = document.createElement('div');
    host.id = 'report-host';
    document.body.appendChild(host);
    host.innerHTML = reportView(window.__batch, '', false);
  });
  const block = page.locator('details.para-block').first();
  await expect(block).toHaveCount(1);
  await block.locator('summary').click();
  await expect(block.locator('.claim')).toHaveCount(2);
  await expect(block).toContainText('甲篇的批判对象被限定在经验层面');
  await expect(block).toContainText('乙篇提出一套简单但稳健的方法');
});

test('旧报告没有段落字段时照常显示论断', async ({ page }) => {
  await page.addInitScript(() => {
    window.__legacy = {
      title: '旧报告', kind: 'paper', coverage: 'fulltext', model: 't', warnings: [],
      sections: [{
        heading: '旧标题',
        claims: [{ text: '旧报告的一条论断。', kind: 'source', evidence: [] }],
      }],
    };
  });
  await page.goto('/');
  await page.evaluate(() => {
    const host = document.createElement('div');
    host.id = 'report-host';
    document.body.appendChild(host);
    host.innerHTML = reportView(window.__legacy, '', false);
  });
  await expect(page.locator('.para')).toHaveCount(0);
  await expect(page.locator('section.report-section .claim').first())
    .toContainText('旧报告的一条论断');
});
