# 论证图谱数据结构（ArgumentGraph）

状态：**节点、归属模型与边抽取均已实施**（`paper_roulette/argument_graph.py`，
2026-12-09）。边由一次独立调用（stage 名 `paper:relate`）在已存在的节点上抽取
日期：2026-12-08（2026-12-09 更新状态）
相关：`docs/ADR-019.md`、`docs/schemas/document-profile-schema.md`、
`docs/schemas/evidence-model.md`、`docs/schemas/cross-paper-relations.md`、
`docs/compliance-remediation.md`

本文定义一个论证图谱的表示。

---

## 1. 要解决什么

现在的报告把一篇论文的论证还原成若干**步骤**（`structure: [{order, name, pages, role, does}]`）。
这对「报告跟随论文自己的论证」够用，但不足以回答另外三个问题：

1. 这篇论文的**主张**是什么，它靠什么成立？（步骤只说明「做了什么」，不说明「主张了什么」）
2. 一个判断**是谁提出的**？（作者的、被引作者的、还是系统的推断）
3. 证据与主张之间是**什么关系**？（支持、限定、反驳，还是只是同时出现）

论证图谱把这三件事显式表示出来。它是**额外的层**，不是替换步骤——步骤仍然是
报告的主干（ADR-015），图谱是让步骤里的话变得可追踪、可比较的结构。

## 2. 节点

```json
{
  "id": "n_claim_001",
  "type": "claim",
  "text": "作者的核心主张（中文转述或原文）",
  "attribution": "author",
  "epistemic_status": "explicit",
  "confidence": 0.91,
  "profile_context": "theoretical_conceptual",
  "evidence": [ ... ],
  "span": {"page": 5, "quote": "Verbatim quotation"}
}
```

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | 本图内唯一。同一篇论文重复分析时允许变化，**不跨运行稳定** |
| `type` | enum | 见节点类型表 |
| `text` | string | 这个节点的内容 |
| `attribution` | enum | 谁提出的，见 §4 |
| `epistemic_status` | enum | 什么知识状态，见 §4 |
| `confidence` | float 0–1 或 null | 模型自评。**不是客观真值**，低置信度允许弃权 |
| `profile_context` | string | 在哪个 Profile 下抽出，用于判断「该类型本应有此节点吗」 |
| `evidence` | list | 见 `evidence-model.md`。**空列表是合法且常见的** |
| `span` | object 或 null | 首选原文落点：PDF 物理页 + 逐字引文 |

### 节点类型

| 类型 | 含义 | 备注 |
|---|---|---|
| `claim` | 核心主张 | |
| `subclaim` | 子主张 | |
| `premise` | 前提 | |
| `evidence` | 支持材料 | 「材料本身」，与主张分开 |
| `concept` | 概念或定义 | |
| `assumption` | 假设 | 作者没说出口但论证依赖它 |
| `inference` | 推理过程 | |
| `objection` | 异议 | |
| `counterexample` | 反例 | |
| `qualification` | 适用范围或限定 | |
| `interpretation` | 阐释性判断 | 人文研究的主要产物，不是「次等证据」 |
| `conclusion` | 结论 | |
| `contribution` | 知识贡献 | |

**不是每篇论文都有全部类型。** 理论建构论文可能只有
`concept` / `assumption` / `inference` / `claim`，没有经验性 `evidence` 节点。
**没有某个类型不构成缺陷**，除非该 Profile 下它本应存在。

## 3. 边（**已实施**）

```json
{"from": "n_claim_001", "to": "n_evidence_004", "relation": "supports",
 "attribution": "author", "confidence": 0.8, "evidence": [ ... ]}
```

关系词表与判断标准见 `cross-paper-relations.md` §1。跨论文边另有一个裁决状态，
不是一个普通关系——同见该文 §2。

**实现方式**：`argument_graph.add_edges()` 在一次独立模型调用
（stage 名 `paper:relate`）之后落地，节点取自已通过逐字核验的论断。
四个拒绝在 `edge()` 里统一执行：

- 指向**图外**节点的边；
- 自环；
- 词表外的关系；
- `not_comparable`——它不是边（它是对一次比较的裁决，没有两个端点）。

再加一条 `add_edges()` 自己的规则：`extends` / `refines` / `reinterprets` /
`reframes` 都在回答「改动了对方的哪一层」，所以**同一对节点上至多成立一个**，
第二个被拒并记 warning。

**边是工具的判断**：每条边的 `attribution` 记为 `system_synthesis`，因为它由
工具提出而非作者陈述。**抽不到边是合法结果**：一篇论断之间确实没有可报告关系的
论文会得到空边集，`warnings` 里说明这一点，而不是看起来像抽取失败。

### 两条硬约束

1. **边不能凭空指向图外的节点。** `from` 与 `to` 必须都在本图的节点集合里。
2. **`not_comparable` 不是边。** 它是对一次比较的裁决，不是两个论断之间的关系。

## 4. attribution 与 epistemic_status 必须分开

这是本设计里最容易被做错的一处，所以单独成节。

**`attribution` 回答「是谁提出的」：**

| 值 | 含义 |
|---|---|
| `author` | 本文作者的明确主张 |
| `cited_author` | 作者转述的他人观点 |
| `reviewer` | 综述/评论者对他人工作的判断 |
| `system_synthesis` | 本工具综合得出的判断 |
| `unknown` | 无法判定 |

**`epistemic_status` 回答「这是什么知识状态」：**

| 值 | 含义 |
|---|---|
| `explicit` | 文中明确写出 |
| `inferred` | 从材料推断出来的 |
| `uncertain` | 材料不足以判定 |
| `disputed` | 文中存在争议 |
| `not_reported` | 作者未报告 |

**为什么必须分开**：一个 `cited_author` 的 `explicit` 主张（作者明确转述了别人明确
说过的话）与一个 `author` 的 `inferred` 主张（我们推断作者大概想说什么）是两种完全
不同的东西。合成一个字段就再也分不开了。

**禁止**：把 AI 的推断标成作者明确陈述。这条在提示词层面已经写了
（`analysis.py` 的 `_SYSTEM`：区分 source / inference / uncertain），但**提示词不是硬约束**——
图谱这一层要做机械校验，见 `evidence-model.md` §4。

## 5. 溯源

每个节点与边都带 `evidence`。允许三种状态，**必须能区分**：

- **有已验证引文**：`evidence` 非空，`span.page` 是真实 PDF 物理页。
- **无引文但有意为之**：如 `assumption`（作者没说，所以没有引文）、
  `system_synthesis` 的综合判断。这时 `attribution` 或 `epistemic_status` 必须相应标明。
- **本来该有却没有**：`epistemic_status = uncertain` 或 `not_reported`。

第三种与第二种在界面上必须能分辨。**「找不到证据」与「这类节点本就不需要证据」
不是同一件事**——这正是当前三值状态（`grounded`/`uncertain`/`no_evidence`）
区分不开的地方（见 `docs/AGRA-repo-audit.md` 第二节）。

## 6. 与现有结构的关系

| 现在有 | 关系 |
|---|---|
| `structure: [{order, name, pages, role, does}]` | **保留**。步骤仍是报告主干；`role` 来自 ADR-019 的论证功能词表 |
| `sections: [{heading, claims: [{text, kind, evidence}]}]` | **保留**。图谱不替换它，挂在卡片上作为附加字段 |
| `ledger.fields` | **保留**。图谱节点可以从账本字段抽取，但两者不是一对一 |
| `evidence-model` 的状态词表 | 图谱节点用同一套，六值 |

**实施方式（2026-12-09）**：`argument_graph.from_sections()` 把已通过逐字核验的
论断**投影**成节点，**不新增模型调用**。`attribution` 直接取自分析阶段自己的
`kind` 判定：`kind=source` 且带引文才是 `author`，其余一律 `system_synthesis`。
这样「AI 推断不得冒充作者」这条约束落在执行层，而不是靠提示词。

**迁移原则**：图谱是**新增字段**。旧卡片没有它，读取层按「无图谱」处理，
不能因此判定卡片有问题。`is_empty()` 为真时，界面要说「此记录写于图谱之前」，
而不是「这篇论文没有论证」。见 `docs/schemas/migration-plan.md`。

## 7. 不做什么

- **不做通用论证挖掘。** 目标不是复现某个标注方案，而是让报告里的判断能回指原文。
- **不追求节点数量。** 一篇论文抽出 3 个主张和 12 个主张，前者往往更有用。
- **不强制所有论文都有同一套节点。** 见 §2 末。
- **不把图谱当作评价。** 节点多寡与论文质量无关。

## 8. 待核

- **节点与边的人工标注一致率尚未建立。** 没有基线之前不设任何准确率阈值
  （见 `evaluation-protocol.md`）。
- **`span` 与 `evidence` 是否重复。** 两者都指向原文，本轮保留两者并规定
  `span` 是首选落点，但这条简化在实现时要用真实报告核一遍，可能该合并。
- **跨论文边的存放位置**未定：挂在单篇图谱上，还是单独一张跨论文图。见
  `cross-paper-relations.md` 的相关章节。
