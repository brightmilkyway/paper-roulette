# 旧数据迁移方案

状态：**读取层已实施**（`paper_roulette/migrate.py`，2026-12-09）；
`reports.result` 的批量改写与 Zotero 笔记标注**未实施**（本轮不写回数据）
日期：2026-12-08（2026-12-09 更新状态）
相关：`docs/ADR-019.md`、`docs/schemas/document-profile-schema.md`、
`docs/schemas/evidence-model.md`、`docs/schemas/argument-graph-schema.md`

本文定义从 schema v1（现在的形态）迁到 v2 的规则。核心要求来自 AGRA 提案 §21：
**禁止静默丢弃旧字段，也禁止把不确定的历史信息自动补成确定值。**

---

## 1. 什么算「旧数据」

| 存放处 | 内容 | 迁移风险 |
|---|---|---|
| `runtime-data/discoveries.sqlite` 的 `reports.result` | 已生成的分析报告（JSON） | 报告里嵌着卡片、账本、结构 |
| Zotero 里的笔记 | 由 `attach.py` 写回的报告 | **已离开本机数据库**，改动影响用户的文献库 |
| `ledger` 嵌在卡片里 | 每篇的账本 | 字段与状态词表都要变 |
| `structure` | 论证步骤（含 `role`） | 角色词表已换（ADR-019） |

**Zotero 里那份是特殊的**：它不是我们自己的数据，改写要格外保守。迁移**不重写
已写回 Zotero 的报告**——那些是当时产出的记录。只在界面上标注它属于哪个版本。

## 2. 迁移规则

### 2.1 schema v2 与 v1 并存

新增字段，不删旧字段。读取层同时认两种：

```
如果数据有 schema_version == "2.0" → 按 v2 读
否则 → 按 v1 读；v2 字段按缺失处理，标记 migrated: false
```

**不写回、不改写。** 迁移是读取层的解释行为，不是数据改写。这样：
旧报告保持原样可查，新报告写 v2，任何一步都能回退。

### 2.2 字段映射

| v1 | v2 | 说明 |
|---|---|---|
| `ledger.kind` | `research_profiles[0].profile` | 见 §2.3 映射表 |
| `ledger.coverage`（字符串 `fulltext`/`abstract`/`metadata`） | `coverage` 对象 | 可机械展开，见 §2.4 |
| 无 | 三个分类轴 | 置 `[]` + `needs_review: true` |
| 无 | `ArgumentGraph` | 置 null |
| `structure[].role`（旧 AZ 词表） | `structure[].role`（新词表） | **不能自动映射**，见 §2.5 |
| 字段状态 `no_evidence` | 六值状态 | 见 `evidence-model.md` §5 |

### 2.3 kind 的映射

| v1 `kind` | v2 `profile` | 可靠度 |
|---|---|---|
| `theoretical` | `theoretical_conceptual` | 直接对应 |
| `empirical` | `empirical` | 直接对应 |
| `method` | `methods_models_resources` | 直接对应 |
| `review` | `literature_review_synthesis` | 直接对应 |
| `unknown` | 空 + `needs_review: true` | **不猜** |

四条能直接对应，因为 v1 的取值本来就是按研究类型分的。`unknown` 不映射成
任何 Profile——它当初的意思就是「判不出来」，现在也一样。

**注意**：v1 的 `review` 不细分综述类型。v2 要求先识别综述类型再定分析程序，
所以旧 `review` 卡片迁到 `literature_review_synthesis` 后，
综述类型一栏标 `needs_review`，不假定它是系统综述。

### 2.4 coverage 的展开

| v1 | v2 |
|---|---|
| `fulltext` | `{metadata: true, abstract: true, full_text: true, pages_read: null, total_pages: null}` |
| `abstract` | `{metadata: true, abstract: true, full_text: false, ...}` |
| `metadata` | `{metadata: true, abstract: false, full_text: false, ...}` |

`pages_read` / `total_pages` v1 没有记，**填 null 而不是 0**——
0 会读成「读了 0 页」，null 读成「不知道」。

### 2.5 角色词表不能自动映射（重要）

旧角色是 AZ 的七个标签，新词表是本项目自撰的十个角色。两组词表**没有一一对应**：

| 旧角色 | 能否映射 |
|---|---|
| `OWN`（本文自己的工作） | 否。新的「立论」族里，`conceptualizing`/`theorizing`/`methodizing` 三者都可能是它 |
| `AIM` | 近似 `questioning`，但旧 `AIM` 也用于目标声明之外 |
| `BACKGROUND` | 近似 `situating` |
| `CONTRAST` | 近似 `contesting`，但旧 `CONTRAST` 只表示「指出分歧」，不含反驳 |
| `OTHER`、`BASIS`、`TEXTUAL` | **无对应**。新词表按「为论证做了什么」分，不按归属分 |

**结论：旧报告里的 role 一律置空并标 `needs_review`，不做自动映射。**
理由是不能因为标签名看起来像就断定语义相同——这正是许可问题之外该避免的另一个错误。
旧报告的角色信息丢失是**已知代价**，界面须说明。步骤本身（名称、页码、说明）全部保留。

### 2.6 六值状态的迁移

见 `evidence-model.md` §5 的映射表。其中 `no_evidence` → `not_reported` / `not_found`
无法机械区分，**统一迁到 `uncertain` 并标 `needs_review`**，不猜。

## 3. 迁移的验收

| 检查 | 要求 |
|---|---|
| 旧报告仍能打开 | 迁移后所有 v1 报告渲染不报错 |
| 证据不丢 | 迁移前后，引文条数一致 |
| 页码不丢 | 迁移前后，带页码的证据条数一致 |
| 状态不静默变确定 | 所有 `needs_review` 项在界面上可见 |
| 可回退 | 不写回数据，去掉 v2 读取层即回到 v1 |

**逐条实测，不只看单元测试。** 单元测试里字符串原样进出永远绿；
真实的往返（写进 Zotero → 读回来）才会暴露转义、丢字段、静默接受这类问题。

## 4. 待核

- **`reports.result` 里的旧账本是否都要迁。** 已实施的读取层要求调用方显式经过
  `migrate.migrate_card()`。目前报告读取路径尚未接上——旧报告原样返回，
  新报告本身就带 v2 字段。这一步要不要做、做在读取层还是写入层，需定。
- **写在 Zotero 里的 note 是否要标注版本。** 界面上标容易，
  但改 note 内容等于动用户的文献库，本轮倾向不动。
- **`pages_read`/`total_pages` 是否可从旧报告的页码反推。** 不做。
  最高页码是文本到达的位置，不是论文长度，推出来的数字会被当成事实。
- **实测记录**：v1 账本没有页数字段，所以 `coverage_object` 在只拿到覆盖度字符串时
  沿用记录自己的断言（`fulltext` → `full_text: true`），页数留 None。
  早期实现让 `fulltext` 记录返回 `full_text: false`，与它旁边的字段自相矛盾——
  读者无法判断工具想说的是哪一句。
