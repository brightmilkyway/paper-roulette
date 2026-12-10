# Narrative Generation Layer：架构差距报告

日期：2026-12-10
依据：对当前 `main`（`af74cc7`）实际代码的审查，不是任务书描述的假定。
结论先行：**底层分析能力足够，缺的是「从分析结果到段落论述」这一层。现有报告在
`claims` 处停止，从来没有过 paragraph 这个概念。**

---

## 1. 现有数据流（实测）

### 单篇

```
evidence (pages) → extract:* (分片抽取) → paper:structure (discover_structure)
  → paper:classify (三轴 + Profile) → paper:evaluate (Profile 专属维度)
  → paper:final (报告组装) → paper:relate (论证关系)
```

产出字段（实测 `runtime-data/corpus-final/240601021.json`）：

| 字段 | 内容 | 对本次任务的用处 |
|---|---|---|
| `structure` | 论文自身论证步骤（`order/name/role/pages/does`） | **Planner 的主干**：论述顺序应跟随它 |
| `sections[].claims[]` | 论断 + `kind` + `evidence[]` | Prose Generator 的原料；Verifier 的核对基准 |
| `argument_graph` | 24 节点 / 14 边，16 种关系，`attribution` + `epistemic_status` | **段落内推进**的依据 |
| `evaluation` | 36 维度，无总分 | 段落可承载「这套判据下它站得住吗」 |
| `ledger` | 97 字段 + 六值状态 | 补充性事实 |
| `coverage` / `warnings` | 材料范围、审计警告 | 限定条件，不能丢 |

### 跨文献

`_synthesize` 已有六个阶段（实测源码）：

```
S0 研究设计画像（本地，无模型调用）
S1 可比性（_comparability）
S2 维度发现（动态，非模板）
S3 每维单元格 + 对照
S4 冲突裁决（6 值，含 undetermined）
S5 论证线与缺口
S6 组装（本地；标题即发现的维度）+ prose_variety 检测 + 一次 _smooth_prose 重写
```

**关键发现**：`synthesize` 签名已经是
`(cards, question='', evidence_by_key=None)` —— **已经支持回到原文取证**。

---

## 2. 可直接复用（不要重写）

| 能力 | 位置 | 为什么能直接用 |
|---|---|---|
| 论文结构还原 | `discover_structure()` | 已是论文自身顺序，非模板；有截断重试 |
| 论证关系 | `argument_graph` + `relations.py` | 16 关系带 `why`，正是段落推进所需的"为什么这两点相邻" |
| 证据审计 | `ledger.py` + `evidence[].verified` | 逐字核验已落地，Verifier 只需复用 |
| 可比性 | `_comparability()` | 已强制 S1 先于维度；不可比的对不会在 S3 变分歧 |
| 动态维度 | `S2 dimension discovery` | 非固定模板，已按材料生成 |
| 三轴分类 | `document_profile.py` | 决定单篇用哪套论述策略的依据 |
| 重复检测（第一层） | `prose_variety.py` | 表层语言重复，保留 |
| 归属分离 | `attribution` / `epistemic_status` | **天然满足"不得把 AI 推断写成原文陈述"** |

**结论：本次不新增任何分析能力，只新增表达层。**

---

## 3. 需要扩展

| 项 | 现状 | 要改成 | 影响面 |
|---|---|---|---|
| `sections[]` 结构 | 只有 `heading` + `claims[]` | 增加 `paragraphs[]`，**保留 `claims[]`** | `reportView`、`export`、`attach`、所有报告测试 |
| `_smooth_prose` | 逐 claim 重写，条数顺序不变 | 保留为**旧路径**；新增段落路径 | 不删，作为 baseline |
| `prose_variety` | 只测表层 | 增加第二层：论述组织重复 | 需 Narrative Plan 参与 |
| 导出 | Markdown/HTML 按 sections→claims | 按 paragraphs→claim_refs | `export.py`、`attach.py` |
| 版本兼容 | 无版本字段 | `report_schema` 版本号 + 旧报告读取路径 | 全部读取方 |

**扩展原则**：新字段一律**新增**，不改动既有字段语义。旧报告不含 `paragraphs` 时，
`reportView` 走原路径——这样"旧报告必须能读"是结构性保证，不靠迁移脚本。

---

## 4. 需要新增

### 4.1 `narrative_plan.py`

数据结构（**这是设计决策，不是实现细节**）：

```python
NarrativePlan = {
  'schema_version': 1,
  'central_question': str,        # 本次报告要回答什么
  'thesis': str,                  # 一句话主张（可为空：有的报告无单一论点）
  'beats': [                      # 论述推进单元，不是章节模板
    {
      'id': 'b1',
      'purpose': str,             # 这一段要完成什么论述任务
      'move': str,                # 修辞动作，取自可扩展词表
      'claims': ['claim_id', ...],# 这一段要用的论断（必须已存在）
      'relations': [...],         # 段内推进依据（argument_graph 的边）
      'evidence': [...],          # 证据引用
      'ends_with': str,           # 这一段把论述推进到哪
    }
  ],
  'inter_beats': [...],           # 段间关系：contrast/elaborate/turn/concede
  'uncertainties': [...],
  'limitations': [...],
  'discourse_mode': str,          # 本报告实际采用的论述方式（由材料决定）
}
```

**为什么 `beats` 而不是 `sections`**：`sections` 已经是既有概念且被前端使用；
`beats` 是规划单元，一段可以跨多个既有 section，一个 section 也可以拆成多段。
命名分开，避免"规划"和"呈现"混为一谈。

**`move` 词表可扩展**：不预设"理论演进/竞争解释/方法论比较"这套分类必须用上。
模型可给新 `move` 值并附定义；只要求 `purpose` 说清楚。

### 4.2 `narrative_writer.py`

- `plan_single(card) -> NarrativePlan`：以 `structure` 为骨架
- `plan_batch(cards, comparability, dimensions, conflicts) -> NarrativePlan`
- `write(plan, claims_by_id) -> paragraphs[]`：段落生成，每段带 `claim_refs`

### 4.3 `narrative_verify.py`

校验（任一失败则**退回可审计的旧结果**，不降标准）：

| 检查 | 方法 |
|---|---|
| 每个 `claim_ref` 存在 | 查 claim 表 |
| `source` 类句子有已验证证据 | 复用 `verified` 标记 |
| 归属未错配 | 段内引用的 claim 的 `key` 与句子提及的论文一致 |
| 未新增结论 | 段落不得出现无 `claim_ref` 的实质性事实句（启发式 + 标记） |
| 推断未被写成原文 | `kind=inference` 的 claim 不得被写成"作者指出" |
| 限定条件未丢 | `uncertain` claim 引用的段落必须保留不确定性表述 |
| 证据未丢 | 段落涉及的 claim 的证据数 ≥ 原文 |

### 4.4 第二层重复检测

在 `prose_variety` 增加 `assess_discourse(plan, paragraphs)`：
- 连续 N 段 `move` 相同
- 连续逐篇介绍（段落首句均为"某篇……"且无段间关系）
- 重复总结（段落结论与前面段落重复）
- 段长过度均齐

---

## 5. 版本兼容策略（已定：直接替换）

**决定**：段落是唯一呈现方式，不保留 `sections[].claims[]` 作为并行的呈现路径。
旧报告在实施前存档，不做迁移、不做双路径渲染。

理由（用户 2026-12-10 确认）：现有旧报告都是测试产物，没有保存价值；
双路径会让 `reportView` 永久带一个分支，而兼容的真实成本不在代码里，在于
"两种报告长得不一样"这件事要一直解释。

**但审计层不能删**：`claims` 仍然存在，只是不再作为呈现单位。
段落通过 `claim_refs` 指向它们，用户展开段落时看到的就是这些 claim 及其证据。
「替换」替换的是**呈现**，不是**可审计性**。

```
旧：sections[] = { heading, claims[] }
新：sections[] = {
      heading,
      paragraphs[] = { text, claim_refs[] },
      claims[]     = { id, text, kind, evidence[] }   # 供展开，不直接铺陈
    }
```

### 存档

旧报告存于 `runtime-data/reports-archive-pre-narrative/`（不进版本库），
存档时记录 `git rev-parse HEAD`，便于日后比对"改造前的报告长什么样"。

---

## 6. 与任务书的三处偏离（需确认）

### 6.1 不新增"文风改写"模块

任务书 §三.2 明确说"不需要专门把 AI 句子改得更像人类的模块"。本设计遵守：
**段落由 Planner 决定结构，Writer 按结构写**，不做事后润色。
现有 `_smooth_prose` 保留为旧路径的 baseline，不在新路径里调用。

### 6.2 `prose_variety` 分数不参与质量判断

任务书 §七 要求。本设计里检测器只做**触发重写**与**报告自陈**，
不输出"质量分"，也不作为 Phase 4 的评价指标。

### 6.3 Phase 4 的人工盲评我做不了

任务书要求"尽可能进行人工盲评"。我可以生成对照材料、固定材料、评分表，
**但盲评本身需要人**。这一项会在交付时明确标为「待你完成」，不假装做过。

---

## 7. 实施顺序（Phase 2 起）

| 步 | 内容 | 验收 |
|---|---|---|
| 1 | `narrative_plan.py` + 单篇 Planner | 四篇真实论文各产出 plan，人工看结构是否跟随论文 |
| 2 | `narrative_writer.py` + Verifier | 段落生成，验证全通过 |
| 3 | 接入 `analyze()`，新字段可选 | 旧测试全绿 |
| 4 | 跨文献 Planner | 四篇综合，比对旧 `_smooth_prose` 输出 |
| 5 | 前端段落渲染 + 展开 claim | 界面测试 |
| 6 | 导出适配 | Markdown/HTML/Zotero 往返核对 |
| 7 | 第二层检测 | 能抓到"连续逐篇介绍" |
| 8 | 对照评估材料 | 材料 + 样例 + 评分表（盲评待人工） |

**不做的事**：不改 `analysis.py` 的分析阶段，不动 `ledger` 的六值语义，
不删 `_smooth_prose`，不合并其他未成熟模块。

---

## 8. 三个决策点（已确认 2026-12-10）

1. **数据结构**：直接替换，`paragraphs` 成为唯一呈现方式；`claims` 保留供展开审计；
   旧报告存档不迁移。见 §5。
2. **单篇段落数**：不设硬上限，但 Planner 必须为每段说明 `purpose`。
   经验上 4–8 段；超过 10 段通常意味着在填模板——不阻止，但第二层检测会标记。
3. **Phase 4 盲评**：我出固定材料、新旧样例与评分表；盲评由用户安排他人完成。
   交付时明确标为「待人工完成」，不假装做过。

---

## 9. 真实运行暴露的五个缺陷（2026-12-10）

单元测试全绿之后，在真实论文上跑跨文献综合，连续暴露五个缺陷。**五个都不是模型不会写。**
前四个是本层自己的代码把已经写好的东西弄丢了，共性是同一种错误：
把「某一部分不合格」处理成「整份作废」，或者用一个算术巧合代替一个真实的位置。
第五个在前端，让读者的核查入口静默失效。

### 9.1 论断预算按卡片顺序分配，末篇几乎拿不到

`plan_data_batch` 原先按 `cards` 顺序填满 60 条论断预算。实测三篇（30 / 24 / 26 条）：

| | 修复前 | 修复后 |
|---|---|---|
| 第 1 篇 | 30 条 | 20 条 |
| 第 2 篇 | 24 条 | 20 条 |
| 第 3 篇 | **6 条（26 条里的）** | 20 条 |

第三篇只拿到自己 26 条里的 6 条，规划器找不到可用材料，**为它编了一个不存在的论断 id**，
计划校验失败。跨文献规划要求每篇都被代表，预算必须轮流花，不能按卡片顺序。

### 9.2 一条无效引用导致整份计划被丢弃

校验失败时 `plan['beats'] = []`——整份计划清空，报告退回论断列表。这正是本层要消除的形态。
实测：七段计划里只有一段引用了不存在的论断，**另外六段本来可写**，却一起消失。

改为 `narrative_plan.salvage()`：只去掉不可用的段落与引用，留下能写的；
全部不可用才退回论断列表，并把原因写进 warnings。逐段降级，不是整份作废。

### 9.3 批量规划器拿得到「不可引用」的论断

`plan_data_single` 早就把「`source` 类型但没有通过逐字核验的引文」的论断排除在外——
这类论断**必然被核验器拒绝**，给了就是让人规划一个注定失败的段落。
`plan_data_batch` 没有做这件事。实测：规划器把 3 条这样的论断分给一段，
那段正是两个被丢弃段落之一。

修复后批量规划器同样排除，并把它计入 `claims_not_citable` 回报给规划器
（排除但不说，会让规划器以为论文内容比实际少）。

### 9.4 段落被塞进维度小节，标题与内容不符

前三个缺陷修好后，段落出来了，但**落位是错的**。原因是数据结构错配：

- 批量报告的 `sections` 是**发现的维度**，里面装的是跨篇推断出的对照论断；
- 段落的 `claim_refs` 指向的是**各篇自己的**论断 id（`DA2019:s5.c2`）。

「这段属于哪个维度」没有正确答案。但原代码还是给了一个：
`_claim_home` 用 `cursor % len(sections)` 把每篇的论断映射到维度小节上——
纯属算术巧合。实测 `DA2019:s5.c2`（该篇讲 Vierthaler PCA 的那节）被映射到
「证据缺口与待解问题」，于是标题在描述段落根本不在谈的东西。

**改法**：论述自成小节，标题取自 plan 里该段的 `purpose`（规划本来就写了每段要做什么），
维度小节整段留在后面作为证据基础。原来那种「维度小节里夹段落」的形态取消。

### 9.5 前端展开核查对跨文献报告完全失效

`sectionView` 用位置匹配 `s{index+1}.c{k+1}` 找段落依据的论断。
跨文献的 id 带论文前缀（`KEY:s1.c1`），**永远不可能等于** `s1.c1`，
所以每篇跨文献报告的「依据 N 条论断 · 展开核查」都是空的——
读者失去了核查入口，而这正是本层存在的理由。修法是让论断带上自己的 id，
按 id 匹配；位置匹配保留给没有 id 的旧报告。

### 9.6 修复后的实测结果

同一批三篇、同一模型、同一设置：

| | 修复前 | 修复后 |
|---|---|---|
| 规划段数 | 7（校验失败→清空为 0） | 5–6 |
| **实际产出段落** | **0** | **5–6（全部规划段落都落成段落）** |
| 呈现形态 | 论断列表 | 段落自成小节，维度小节作为证据基础 |

**这个数字不能当作质量结论**——它只说明代码不再吃掉自己的产出、
标题不再描述段落没在谈的东西、读者的核查入口不再失效。
段落读起来好不好，仍然只能由人来判断（§6.3）。

### 9.7 仍未做到的

`_attach_by_home` 保留为无 plan 时的回退路径（旧报告、未重规划的调用）。
它仍带 9.4 描述的错配问题——**这条路径现在是死代码中的活缺陷**：
若将来有调用方只传 `claim_home` 而不传 plan，就会重新走进 9.4。
待定：是删掉这条回退，还是给它一个诚实的标题（如「对照与证据」）。
