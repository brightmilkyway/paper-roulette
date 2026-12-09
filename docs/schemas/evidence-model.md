# 证据与来源模型（EvidenceRecord）

状态：**六值缺失状态已实施**（`paper_roulette/field_status.py`，2026-12-09）；
新增 source 类型（`metadata`/`user_note`）与 `locator` 字段仍为**设计初稿，未实施**
日期：2026-12-08（2026-12-09 更新状态）
相关：`docs/ADR-019.md`、`docs/schemas/argument-graph-schema.md`、
`docs/schemas/document-profile-schema.md`、`docs/compliance-remediation.md`

本文定义一条证据记录长什么样，以及它如何被验证。**其中的验证规则不是新设计**——
它们已经在 `ledger.py` 与 `analysis.py` 里运行，本文把它们写成明确规范，
再补上当前缺少的部分。

---

## 1. 现已在运行的规则（已核实）

以下规则今天就在代码里，是设计的既成前提：

| 规则 | 位置 |
|---|---|
| 引文必须能在指定来源中**逐字**找到（空白归一化后子串匹配） | `ledger._verify()` |
| `page` 只能是证据里真实出现的 PDF 物理页；摘要的 page 必须为 null | `analysis._citation()` |
| 印刷页码绝不推算 | `analysis.py:99`（`_SYSTEM`） |
| 无法验证的引文被移除，并写进 warnings | `analysis._validated_claims()` |
| `source` 类论断若没有有效引文，降级为 `uncertain` | `analysis.py:335-337` |
| 跨文献论断不得标为单篇原文陈述 | `analysis.py:338-340` |
| 输出被长度截断则**整体不采纳** | `analysis.py:934` |
| 验证口径被写进结果：`normalized_whitespace_exact_substring` | `analysis.py:1283` |

**这套机制是本项目最该保住的东西**（AGRA 提案 §20.2 的八条，逐条核实全部存在）。
schema v2 不能破坏其中任何一条。

## 2. 一条证据记录

```json
{
  "key": "ABCD1234",
  "page": 5,
  "quote": "Verbatim quotation from the page",
  "source": "pdf",
  "verified": true,
  "locator": {"kind": "pdf_page", "page": 5}
}
```

| 字段 | 规则 |
|---|---|
| `key` | Zotero 条目 key。**不得出现不存在的 key** |
| `page` | PDF 物理页（从 1 起）；`source=abstract` 时必须为 null |
| `quote` | 逐字原文；不翻译、不改写。上限 500 字符（现为 240） |
| `source` | `pdf` 或 `abstract`。**新增值见 §3** |
| `verified` | 是否通过逐字校验。**只有 true 的才可作原文事实** |
| `locator` | 定位方式，让「回指原文」可机械执行 |

## 3. 新增的来源类型（本方案新增，未实施）

现在只有 `pdf` 与 `abstract` 两个值。AGRA 提案要求覆盖更多材料，新增值必须
**各自有独立的验证方式**，否则就是给「无法验证的东西」开一个后门：

| source | 含义 | 验证方式 |
|---|---|---|
| `pdf` | PDF 正文页 | 该物理页文本的归一化子串 |
| `abstract` | 题录摘要 | 摘要文本的归一化子串 |
| `metadata` | 题录字段（标题、刊名、年份） | 与题录字段逐字比对 |
| `figure_caption` | 图注 | 该页文本的子串（**已实现**，见 `figure_scan`） |
| `user_note` | 用户自己的笔记 | 与用户笔记文本比对，**不得当作论文的原文** |

**关键约束**：`figure_caption` 已经在运行，但图本身**没有被读取**，所以只能说
「图注怎么讲」，不能说「图显示」。这条限制继续有效。

## 4. 归属与知识状态：机械校验（本方案新增）

只靠提示词约束「不要把 AI 推断写成作者明确主张」是不可靠的。图谱层要做机械校验：

| 检查 | 规则 | 违反时 |
|---|---|---|
| 来源型论断必须有已验证证据 | `attribution=author` 且 `epistemic_status=explicit` 且 claim 性质为 source → `evidence` 必须非空且 `verified` | 降级为 `epistemic_status=uncertain` |
| 系统综合不得冒充作者 | `attribution=system_synthesis` 的节点，证据只能来自多篇材料且必须标注 | 降级或丢弃 |
| 引用不存在的 key 或页码 | `key` 必须在本次材料集合里；`page` 必须在证据里 | **丢弃该节点**，写进 warnings |
| 跨文献论断 | 证据涉及多个 key 的论断不得标为单篇原文陈述 | 标为综合推断 |

**这是「约束落在执行层」的具体做法**——不靠提示词提醒，靠读回时的检查。

## 5. 信息缺失状态：六值（**已实施**）

状态：2026-12-09 实施于 `paper_roulette/field_status.py`。
AGRA 提案 §11.5 要求统一六值。此前只有三值（`grounded`/`uncertain`/`no_evidence`），
**区分不开「作者没报告」与「我们没读到」**。现为：

| 状态 | 含义 | 谁来判定 |
|---|---|---|
| `present` | 找到了相应信息 | 抽取层 |
| `not_applicable` | 对该研究类型不适用（如哲学论文没有「样本量」） | Profile 路由 |
| `not_reported` | 作者未报告（读了全文，作者就是没写） | 抽取层（需全文覆盖） |
| `not_found` | 在**已读取材料中**没找到 | 抽取层 |
| `source_incomplete` | 材料不足以判断（只有摘要） | 覆盖度判定 |
| `uncertain` | 存在歧义 | 抽取层 |

**判定的硬前提**：`not_reported` 只有在**全文覆盖**时才允许。只有摘要时说
`not_reported` 是把「我们没读到」说成「作者没写」，这是本设计要禁止的核心错误之一。

**迁移**：旧的 `no_evidence` 需按下表拆分，无法可靠映射的标 `uncertain` 并加
`needs_review`，**不静默补成确定值**（AGRA 提案 §21）。

| 旧值 | 新值 | 依据 |
|---|---|---|
| `grounded` | `present` | 有已验证引文 |
| `uncertain` | `uncertain` | 直接对应 |
| `no_evidence` + 覆盖度=fulltext | **迁为 `uncertain` + `needs_review`** | 旧值无法区分「作者未报告」与「未找到」，不猜（实现在 `migrate.migrate_field`） |
| `no_evidence` + 覆盖度=abstract/metadata | **迁为 `uncertain` + `needs_review`** | 同上：旧记录本身没记是哪一种情况 |

**实测修正**：原方案设想按覆盖度把 `no_evidence` 拆成 `not_reported` 或
`not_found`。实现时发现做不到——旧记录存的是**一个词**，覆盖度是**另一个字段**，
两者的组合不足以判定当初是哪一种缺失。所以旧值一律迁到 `uncertain` 并标
`needs_review`，由界面提示人工确认。新记录则由 `field_status.absence_status()`
按覆盖度当场判定：全文本才会说 `not_reported`。

## 6. 证据预算与公平性（已在运行）

`ledger.slice_evidence()` 与 `analysis._fair_slices()` 按篇轮转分配证据预算，
避免前面的论文吃光额度。这条规则继续有效，schema v2 不得改变它的语义：
**证据预算是按篇分配的，不是全局的。**

## 7. 待核

- ~~**`no_evidence` → `not_reported` / `not_found` 的机械判据未定。**~~ 已在实现中
  结清：旧记录无法判定，一律迁 `uncertain` + `needs_review`（见 §5）。
- **新记录里 `not_found` 与 `not_reported` 的实际区分率未实测。** 全文本覆盖且
  规则未命中时，判定层一律给 `not_reported`；严格说那也可能是「规则没找到」。
  这条要靠真实语料抽查才知道要不要再分一层。
- **新增 source 类型的验证成本未实测。** `metadata` 与 `user_note` 的验证方式
  写着「逐字比对」，但尚未实现，与现有 `_verify()` 的复用程度需实现时核定。
- **`locator` 与现有 `page` 字段的冗余。** 尚未实现；实现时可能该合并。
