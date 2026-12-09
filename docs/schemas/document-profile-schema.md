# 文档画像 schema v2（DocumentProfile）

状态：**三轴结构与多标签已实施**（`paper_roulette/document_profile.py`，2026-12-09）；
**从正文自动判定三轴未实施**（当前只在迁移时从旧 `kind` 折叠出研究画像，并标
`needs_review`）
日期：2026-12-08（2026-12-09 更新状态）
相关：`docs/ADR-019.md`、`docs/schemas/research-profiles.md`、
`docs/schemas/argument-graph-schema.md`、`docs/schemas/evidence-model.md`、
`docs/schemas/migration-plan.md`、`docs/compliance-remediation.md`

本文定义 schema v2 的文档画像：三个独立分类轴加上 Profile 归属与覆盖度。
**当前分类仍是单一互斥值** `PAPER_KINDS = ('theoretical', 'empirical', 'method',
'review', 'unknown')`（`ledger.py:41`）——它继续用于决定抽取哪套字段集，
而画像作为新增结构挂在旁边。

---

## 1. 为什么换掉单一互斥分类

当前 `classify_paper()` 的设计本身不差：它已经在信号不足或平局时**弃权**
返回 `'unknown'`（`ledger.py:279-282`），这与「不把没找到误判为不存在」是同一个思路。

问题在**一个值承载了三个不同的问题**：

- 「作者写的是什么文本？」（一篇论文可以是会议论文，同时是实证研究）
- 「作者在做什么知识活动？」（实证检验、理论建构、阐释可以并存）
- 「作者依据什么建立主张？」（实验、文本、档案、形式化）

一篇论文可能同时是理论研究与规范性论证。压成一个互斥值，就只能丢掉其中一半。

## 2. 三个独立轴

三个轴**允许多标签**，每个标签各带置信度、依据与是否需要人工确认。

### 2.1 Document Genre（文本类型）

回答「作者写的是什么文本」。值：`research_article`、`review_article`、`essay`、
`book_chapter`、`conference_paper`、`dissertation`、`research_report`、
`method_resource_paper`。

### 2.2 Knowledge Operation（知识活动）

回答「作者正在进行什么知识活动」。值：`empirical_testing`、`interpretation`、
`theory_construction`、`theory_synthesis`、`conceptual_analysis`、
`normative_argument`、`historical_explanation`、`method_development`、
`evidence_synthesis`、`formal_derivation`、`speculative_reasoning`。

### 2.3 Evidence Regime（证据制度）

回答「作者依据什么建立主张」。值：`empirical`、`experimental`、`statistical`、
`interview_observational`、`textual`、`archival`、`historical`、`conceptual`、
`formal_mathematical`、`computational`、`mixed`。

### 2.4 轴的选择是自撰的，不是抄来的

这三个轴的划分与取值**由本项目自行设计**。文献综述类型学（如各类 review typology）
与论证标注方案中有受 NonCommercial 条款限制的分类表，**不复制其标签定义、分类表
或说明文字**。可以研究其**方法思想**（「文本类型可以被分类」这一层），但具体
表达必须独立撰写。见 `docs/compliance-remediation.md`。

## 3. Profile 归属

```json
{
  "research_profiles": [
    {"profile": "theoretical_conceptual", "confidence": 0.88, "status": "provisional",
     "modules": ["formal"]}
  ]
}
```

- 一个主 Profile 加零到多个可组合模块。Profile 定义见 `research-profiles.md`。
- `status` 三值：`provisional`（仅题录/摘要）、`confirmed`（有全文依据）、
  `needs_review`（置信度低或有冲突信号）。
- **题录阶段的分类必须标 `provisional`。** 不得把仅凭标题摘要的推断
  当作全文分析结果。

## 4. 完整结构

```json
{
  "schema_version": "2.0",
  "document_id": "PAPER_KEY",
  "document_genres": [
    {"label": "research_article", "confidence": 0.92, "evidence": [], "needs_review": false}
  ],
  "knowledge_operations": [
    {"label": "theory_construction", "confidence": 0.86, "evidence": [], "needs_review": false}
  ],
  "evidence_regimes": [
    {"label": "conceptual", "confidence": 0.94, "evidence": [], "needs_review": false}
  ],
  "research_profiles": [
    {"profile": "theoretical_conceptual", "confidence": 0.88,
     "status": "provisional", "modules": []}
  ],
  "coverage": {
    "metadata": true,
    "abstract": true,
    "full_text": true,
    "pages_read": 18,
    "total_pages": 18
  },
  "warnings": []
}
```

## 5. 硬约束

1. **分类允许多个结果。** 单标签输出是允许的，但必须是**判断**的结果，不是结构上只能有一个。
2. **置信度不是客观真值。** 它是模型自评，低置信度允许 `abstain`/`unknown`。
3. **题录阶段必须标 `provisional`。** 见 §3。
4. **不得把仅凭标题摘要的推断呈现为全文结论。** 界面与报告都要说清依据来源。
5. **`coverage` 必须如实。** `pages_read` 与 `total_pages` 不一致时，报告须显式说明
   低覆盖率（AGRA 提案 §23 的发布门槛之一）。

## 6. 与现有字段的关系

| 现在 | schema v2 | 迁移 |
|---|---|---|
| `ledger.kind`（单一值） | `research_profiles[].profile` | 见 `migration-plan.md` 映射表 |
| `ledger.coverage`（字符串） | `coverage` 对象 | 字符串可机械展开 |
| 无 | 三个轴 | 新增，旧卡片为 `[]` + `needs_review` |
| `ledger.fields` | **保留** | 字段集按 Profile 变化 |

**旧字段继续可读。** schema v2 是新增，不是替换；在迁移验证完成前不删除旧字段。

## 7. 待核

- **三个轴还没有从正文自动判定。** 已实施的是数据结构、多标签归一、置信度与
  弃权规则；判定本身尚未接进分析流程。当前 `build_ledger` 只做迁移式折叠：
  从旧 `kind` 推出研究画像，三轴留空并标 `needs_review: true`（`migrated` 为真），
  界面据此说「未做三轴判断」。
- **取值表尚未在真实语料上校准。** 现在的取值是按学科经验列的，
  可能在实际论文上出现「哪个都不像」的常见情况，需要用真实语料核。
- **一个标签的 `evidence` 该指向什么未定。** 分类依据通常是一段话而不是一句引文，
  当前写作 `evidence: []` 并留空。
- **轴的取值是否够用未验证。** 特别是 Evidence Regime 的
  `interview_observational` 与 `empirical` 在实际判定中可能难以分开。
- **实测记录**：一个只靠标题+摘要的 `classify_paper` 可以返回 `unknown`，
  于是迁移出来的画像既 `migrated: true` 又 `profiles: []`。这是诚实的结果
  （旧类型判不出来就不编一个），但界面必须能说清「未判定」与「判过但不适用」
  的差别，否则读起来像一个 bug。
