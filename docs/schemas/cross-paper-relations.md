# 跨论文关系与分歧裁决

状态：**关系词表、裁决词表、分歧类型、片的边抽取已实施**（`paper_roulette/relations.py`、
`argument_graph.add_edges()`，2026-12-09）；跨论文图（§1.5 的 `{paper_key}:{node_id}`
独立存储）**未实施**——跨论文关系仍存在每条对照的 verdict 里
日期：2026-12-08（2026-12-09 更新状态）
来源：`docs/proposals/AGRA-architecture-upgrade-plan.md` §2.5、§9、§11.2、§16、§17
相关：`docs/ADR-019.md`、`docs/schemas/argument-graph-schema.md`、`docs/schemas/research-profiles.md`、`docs/compliance-remediation.md`、`docs/proposals/AGRA-architecture-upgrade-plan.md`

---

## 0. 范围与读法

本文定义两件事：

1. 论证关系词表（节点到节点，篇内与跨篇）。
2. 跨论文比较的裁决状态与分歧类型。

全文分两种标记，不混用：

- **现已存在**：在 `paper_roulette/analysis.py` 里逐条核实过的行为，附行号。
- **本方案新增**：提案要求、代码里没有。

无法从文件核实的判断标「待核」，并写明缺什么。

本文件不描述实现步骤，也不含任何文献库内容。

## 1. 论证关系词表【本方案新增】

### 1.1 十六个关系

判据写成一句话的操作定义，让人换一个读者也能得出同一个判定。

| 关系 | 中文名 | 何时适用 |
|---|---|---|
| `supports` | 支持 | A 为 B 提供理由，去掉 A 后 B 的可信度下降 |
| `challenges` | 挑战 | A 指出 B 的一处弱点，但不主张 B 不成立 |
| `rebuts` | 反驳 | A 主张 B 不成立或不可接受 |
| `qualifies` | 限定 | A 接受 B，同时缩小 B 的适用范围或加上条件 |
| `defines` | 定义 | A 给出某术语的含义，B 使用该术语 |
| `interprets` | 阐释 | A 对同一材料给出一个解释性判断 |
| `derives_from` | 推导自 | A 是从 B 推出的结果，B 是前提 |
| `instantiates` | 具体体现 | A 是 B 的一个案例、实现或语料 |
| `responds_to` | 回应 | A 针对 B 提出的问题作答或商榷 |
| `extends` | 扩展 | A 在 B 的框架内增加对象、范围或情形，不改动 B 本身 |
| `refines` | 修正 | A 改 B 的操作化、测量或机制细节，B 的框架保留 |
| `reinterprets` | 重新阐释 | A 用新材料或新视角对 B 处理过的对象给出不同解释 |
| `reframes` | 重新界定 | A 改变 B 所处的问题框架或范畴划分 |
| `synthesizes` | 综合 | A 把若干条论断合并为一个更高层的论断 |
| `complements` | 互补 | A 与 B 各覆盖对方没有的部分，方向上不对立 |
| `analogizes` | 类比迁移 | A 把 B 的结构或机制从原领域搬到另一领域，迁移本身是 A 的主张 |

### 1.2 容易混的两对

- `challenges` 与 `rebuts` 之别在主张的强度：前者说「这条有问题」，后者说「这条不成立」。判不出强度时选 `challenges`。
- `extends`、`refines`、`reinterprets`、`reframes` 之别在改动的层次：加对象是 `extends`，改操作化是 `refines`，改对同一对象的读法是 `reinterprets`，改问题框架是 `reframes`。四者在同一对节点上不应同时成立。

### 1.3 方向与两端

关系是边的属性，不是节点的属性。一端是提出方，一端是被作用方，方向不能省。若两端互相作用（A 支持 B，B 又限定 A），写两条边，不写一条无向边。

### 1.4 与代码里已有词汇的关系【现已存在，须区分】

仓库里另有两套看起来相近的词汇，用途不同，不得合并：

| 位置 | 词汇 | 用途 |
|---|---|---|
| `paper_roulette/static/app.js:846-848`、`bridge-graph.js:35` | `similar` / `contains` / `supports` / `conflicts` / `transfers` / `transforms` / `causal` / `unverified` | 跨学科桥接台里**用户手绘**的联系图，供人记录假设 |
| `paper_roulette/bridge.py:31-45` | `structural_correspondence` / `functional_analogy` / `surface_only` / `insufficient_evidence` / `counterexample_found` | 桥接映射的判定 |
| 本文 §1.1 | 十六个关系 | 论证层面由分析产出的关系 |

`bridge.py` 的 `insufficient_evidence`（映射缺证据）与本文 §4 的 `insufficient_evidence`（对照缺证据）字面相同、所指不同。两处同时出现在一份报告里时必须带来源字段区分，否则会读成同一件事。

### 1.5 跨论文边存放在哪里【本方案新增，设计选择】

单篇图谱与跨论文关系不能共用一张图，理由是 `argument-graph-schema.md` §3 的硬约束：边的两端必须在**本图**的节点集合里。跨论文边的两端分属两篇论文，放不进任一张单篇图。

做法：单独一张跨论文图，`from`/`to` 写成 `{paper_key}:{node_id}`。

同时，单篇图谱的 `id` 按 `argument-graph-schema.md` §2 的规定**不跨运行稳定**（重跑单篇分析会变）。因此跨论文边必须自带两端节点的 `text` 与 `evidence` 副本，不能只存 id 引用；否则一次单篇重跑就会让所有跨论文边指向不存在的节点。

## 2. `not_comparable` 不作为论证边【本方案新增】

提案 §11.2 末句要求 `not_comparable` 成为跨论文比较中的独立裁决状态。理由如下，四条各自独立成立：

1. **它没有两端。** 边说的是「这两条主张之间是什么关系」。判为不可比的场合，恰恰常是找不到可对齐的两端。硬写成边，就得给一个不存在的对齐关系编造 `from` 与 `to`。
2. **它的作用面不同。** 一条边在图上影响一处；一个裁决状态决定这条对照是否进入结论段、是否计入分歧统计、是否在综合论证里被禁止当作结论。
3. **它需要被枚举。** 报告层要能直接回答「这一对论文在这个维度上是否被判为不可比」。散在边集合里的一个字符串做不到这点。
4. **它与类型不同轴。** 不可比是对比较的裁决，不是「争的是什么」（见 §3、§4）。

落点：比较层的裁决字段（当前对应 `contrast['verdict']`），不进 `ArgumentGraph.edges`。

## 3. 跨论文分歧类型【本方案新增】

类型回答一个问题：如果这两篇确实构成分歧，争的是什么。

| 类型 | 中文名 | 定义 | 与最近邻的区别 |
|---|---|---|---|
| `empirical` | 实证分歧 | 对同一研究问题、同一被测量的构念，结果方向不同或互斥 | 与解释分歧之别在争的对象：这里争的是数据方向，不是同一批数据的读法 |
| `conceptual` | 概念分歧 | 同一术语被赋予不同定义，或对某概念是否成立有不同判断 | 与概念不可比之别在后果：定义不同但仍能对齐比较对象时才叫分歧，对不齐时判不可比 |
| `interpretive` | 阐释分歧 | 面对同一材料，双方给出不同且不能同时成立的解释 | 与方法论分歧之别在争的层次：这里争的是材料说了什么，不是材料怎么取得 |
| `normative` | 规范分歧 | 对「应当如何」的立场不同，经验证据无法单独裁决 | 与实证分歧之别在可裁决性：后者可由数据裁决 |
| `explanatory` | 解释竞争 | 对同一现象给出两个竞争机制，双方共享同一批证据 | 与阐释分歧之别在对象：这里争的是因果机制，材料通常是同一批观测 |
| `methodological` | 方法论分歧 | 对同一问题该用什么方法、如何操作化、按什么证据标准有不同主张 | 与实证分歧之别在争的层次：这里争的是方法是否恰当，不是结果 |
| `historiographical` | 史学分歧 | 对史料取舍、来源可信度或历史因果给出不同重建 | 与阐释分歧之别在对象：这里的对象是历史过程与史料评价 |

「不能同时成立」是判断的轴：两种解释若都成立，它们是互补或视角不同，不是阐释分歧。

### 3.1 加类型的门槛

类型只有在改变报告说的话时才有用。加一类之前先回答：「这条类型会改变报告的哪一句话？」

各类型的报告落点：`conceptual` 改变术语表与对齐说明；`methodological` 改变方法比较段；`historiographical` 改变史料评价段；`normative` 需要单独成段落，因为它不能由证据裁决；`empirical`、`explanatory`、`interpretive` 改变分歧段里的定性说明。答不出落点的类型不加。

**待核**：`historiographical` 与 `interpretive` 只有在摘要级材料下会大量重叠。区分是否可靠需要一批真实史学论文实测，本轮没有。

### 3.2 实施记录（2026-12-09）

词表落在 `relations.py`：`RELATIONS`（16 个关系）、`DISAGREEMENT_TYPES`（7 类，
各带定义与最近邻之别）、`VERDICTS`（6 个裁决）。

**与本文原稿的两处口径差异**（以代码为准）：

1. 本文第 4.1 节写 `complementary_findings`，代码里是 `complementary`。
2. 本文原稿把 `not_comparable` 的原因（尺度不同 / 概念不同）当作两个裁决名。
   实现时改成：裁决是 `not_comparable`，**原因**写在 `not_comparable_reason`
   （`NOT_COMPARABLE_REASONS` 保留 `scale_mismatch` / `concept_mismatch` 两个键）。
   理由是两个原因指向同一个裁决，当成两个裁决会让下游要处理两种「不可比」。

**旧的五个裁决名保留在 `LEGACY_VERDICT_MAP` 里**，旧报告读得出来，且
`check_pair` 在结果上标 `legacy: true`，界面据此说明这条来自旧记录。
旧原因码经 `readable_reason()` 译成中文句子再进报告——这一步是被测试抓出来的：
未翻译时报告里会出现 `concept_mismatch` 这样的 token，正是旧词表漏进报告的方式。

**单篇内的边已实施**：`argument_graph.add_edges()` 在一次独立模型调用
（stage 名 `paper:relate`）之后落地，节点取自已验证的论断。四项拒绝在 `edge()` 里
统一执行：指向图外节点、自环、词表外的关系、以及 `not_comparable`（它不是边）。
另加一条：`extends`/`refines`/`reinterprets`/`reframes` 描述「改了对方的哪一层」，
同一对节点上至多成立一个，第二个被拒并记 warning。

**跨论文图仍未实施**：§1.5 说的 `{paper_key}:{node_id}` 独立图没有建，
跨论文关系目前只存在每条对照的 verdict 里。将来要单独建图时须记住 §1.5 的另一条：
单篇节点 id 不跨运行稳定，边必须自带两端的 text 与 evidence 副本。

### 3.3 可比性分析（S1）已实施（2026-12-09）

`analysis._comparability()` 在**设计比较维度之前**运行，作为合成的第一段。
顺序是要紧的：一条维度若建立在两篇不可比的论文之上，后面任何阶段都改不回来。

**一条硬规则**：S1 判为不可比的一对，在 S3 裁决里**不能再作为分歧出现**。
实现在 `_blocked_pair()`：裁决若给出 `genuine_disagreement` 而这一对已被判不可比，
则改成 `not_comparable` 并把 S1 的理由写进去，同时记 warning。
理由：若后面的阶段能推翻前面的判断，可比性分析就只是装饰。

**失败不阻断**：可比性调用失败时按「全部可比」继续，但 `judged: false` 且写进
warnings——报告据此说明「本次未做可比性判断」，而不是默默假定可比。

**逐对判断不必穷举**：只报有实质问题的配对。点名了本批之外的 key 的配对会被丢弃，
因为它会把读者指向一次从未发生的比较。

## 4. 裁决状态与类型必须分开【已实施】

### 4.1 六个裁决状态

提案 §2.5 要求系统必须允许输出六种结果，这里给它们定名：

| 裁决 | 中文名 | 含义 |
|---|---|---|
| `genuine_disagreement` | 真实分歧 | 同一问题、同一构念，结论方向相反或互斥 |
| `different_perspectives` | 视角不同 | 双方各自成立，站位不同（方法传统、学科、分析层次） |
| `complementary_findings` | 互补 | 各覆盖对方没有的部分 |
| `not_comparable` | 不可比 | 比较本身不成立：对象、尺度、时间、语言、测量工具或证据层级不同 |
| `insufficient_evidence` | 证据不足 | 做了判定，材料不足以支持任何一方 |
| `undetermined` | 暂时无法判断 | 没有做出判定（流程未产出、模型弃权、输入缺失） |

`insufficient_evidence` 与 `undetermined` 不能合并。前者是一次有依据的判定，后者是判定缺失。

**现已存在**：`analysis.py:1799-1812` 把**非法**类型落到 `insufficient_evidence`（1804-1806），`analysis.py:1979` 把**缺失**裁决也落到 `insufficient_evidence`。两处都是粗判据覆盖细判据：`undetermined` 在当前实现里没有位置。本方案要把 1979 处的兜底改为 `undetermined`，1806 处改为 `undetermined` 并记 warning。

### 4.2 两个轴

- 裁决回答：这一对论文在这个维度上构成了什么。
- 类型回答：若构成分歧，争的是什么。

一条对照可以同时有类型与裁决。反过来，裁决为空时类型必须为空。

### 4.3 合法与不可能的组合

必须同时给出类型：

- `genuine_disagreement`。说有分歧却说不出争什么，不构成一条记录。

类型可选：

- `different_perspectives`、`complementary_findings`。互补可以是方法互补或概念互补，视角不同也常落在概念或方法论上。

类型必须为空：

- `not_comparable`、`insufficient_evidence`、`undetermined`。判定还没成立时给类型，等于给一个没有依据的标签。

**不可能的组合一览**：

| 组合 | 为什么不可能 |
|---|---|
| `not_comparable` + 任何类型 | 比较不成立，谈不到争什么 |
| `insufficient_evidence` + 任何类型 | 类型本身没有依据 |
| `undetermined` + 任何类型 | 未做判定 |
| `not_comparable` + `complementary_findings` | 不可比否认比较成立，互补断言了一种关系 |
| `complementary_findings` + `empirical` | 互补要求方向上不对立，实证分歧要求方向不同 |
| `different_perspectives` + `empirical` | 实证分歧可由数据裁决，视角不同承认双方各自成立 |
| `genuine_disagreement` + 类型为空 | 见上 |

这张表要落成机械校验，不靠提示词。

## 5. 映射到现有 `CONFLICT_LABEL`【现已存在 + 迁移动作】

### 5.1 现状（核实于 `analysis.py:81-87`）

```python
CONFLICT_LABEL = {
    'real_conflict': '真实分歧',
    'scale_mismatch': '尺度或对象不同，不可互证',
    'concept_mismatch': '同一术语不同定义，不可直接对比',
    'complementary': '互补',
    'insufficient_evidence': '证据不足以判定',
}
```

配套行为（均已核实）：

| 行为 | 位置 |
|---|---|
| triage 阶段按条裁决，输出 `type`/`why`/`strength`/`needs` | `analysis.py:1758-1773`、1797-1812 |
| 提示词列出五个合法值，非法值落 `insufficient_evidence` | `analysis.py:1761`、1804-1806 |
| 强度 0–10，`≥8` 可报告、`5–7` 待核、`<5` 不进结论 | `analysis.py:1768`、1807-1810 |
| 裁决文字带中文标签进 claim 文本 | `analysis.py:1903-1906` |
| 固定小节「真实分歧」「不可比（尺度/对象/概念）」「互补关系」 | `analysis.py:1919-1931` |
| `conflicts` 字典按五个键分桶 | `analysis.py:1972-1983` |
| 演示模式硬编码同样五个键 | `demo.py:1059-1061` |
| 测试断言 `scale_mismatch` 与 `real_conflict` 互不混用 | `tests/test_analysis.py:410-420` |

### 5.2 逐值映射

| 旧值 | 新裁决 | 动作 |
|---|---|---|
| `real_conflict` | `genuine_disagreement` | 改名。语义与三条件判据保留 |
| `scale_mismatch` | `not_comparable` | 拆：不可比的原因移入子字段 `reason`（对象/尺度/时间/语言/测量工具/证据层级） |
| `concept_mismatch` | `not_comparable` | 同上，`reason=concept` |
| `complementary` | `complementary_findings` | 改名。语义保留 |
| `insufficient_evidence` | `insufficient_evidence` | 保留，语义不变 |
| 无 | `different_perspectives` | 新增 |
| 无 | `undetermined` | 新增（替代当前两处兜底） |

`scale_mismatch` 与 `concept_mismatch` 从顶层类型降为 `not_comparable` 的两种原因，因为二者问的都是「这次比较成不成立」，与裁决状态同轴。

### 5.3 向后兼容（具体做法）

1. **保留只读别名表。** 新增 `LEGACY_CONFLICT_ALIASES`，把旧键映射到新裁决。读取时先查新键，未命中再查别名。**不得从 `CONFLICT_LABEL` 删除 `scale_mismatch` 与 `concept_mismatch`**：它们是旧报告 `conflicts` 的实际键，也是提示词里写死的枚举值。删掉会让旧报告的分歧段整体为空，并让模型返回值全部落进兜底分支。
2. **不重写已存报告。** 兼容放在读取层，`store.py` 不动。全仓搜索 `conflicts` 的命中只在 `analysis.py` 与 `demo.py`，`store.py`、`export.py` 不读这个字段（`export.py:69-84` 只遍历 `sections`）。
3. **前端可见影响有限但要知道在哪。** `app.js:699-700` 与 `export.py` 都不按 `conflicts` 的键渲染，裁决已经拼进 claim 文本。因此改名后用户看到的变化集中在文本里的中文标签，读屏与导出结构不变。
4. **三处硬编码必须同步改**：`analysis.py:1973-1974` 的分桶键元组、`demo.py:1059-1061` 的同名元组、以及 `analysis.py:1995` 的 `verification` 标记 `input_card_citation_allowlist_min_pairs_2`（`demo.py:1083` 是同一常量的副本）。只改一处会让演示报告与真实报告字段形状不一致，这是本项目已经踩过的坑（见长期记录：改文案要全仓扫旧称呼与交叉引用）。
5. **旧报告的中文标签保留原样。** `CONFLICT_LABEL` 的值直接进 claim 文本，改名时中文 gloss 一并更新，已存报告里的文字不回改。

## 6. 硬规则：不得制造争议

### 6.1 现已存在（核实）

| 规则 | 位置与形态 |
|---|---|
| 一条对照必须点名至少两篇论文 | `analysis.py:1730-1735`：`pairs` 去重后不足两个 key 即丢弃，写 warning「已丢弃只涉及单篇论文的「对照」论断。」 |
| 引文必须逐字校验才可引用 | `analysis.py:1552-1571` 的 `verify()`：只接受卡片已有引文，或能对回原文页的检索引文 |
| 判定真实分歧前须核对引文方向 | `analysis.py:1770-1772` 提示词明确要求；`docs/ADR-005.md` §4 记同一条 |
| 不得新增输入里没有的对照 | `analysis.py:1769` |
| 未裁决的对照不静默消失 | `analysis.py:1979` 兜底为 `insufficient_evidence` |
| 不可比不得写成结论 | `analysis.py:1831` 综合论证阶段规则④ |
| 强度不足的不进结论 | `analysis.py:1768` |
| 测试守住这几条 | `tests/test_analysis.py:423-446`（单篇对照被丢弃）、`410-420`（不可比不得报成分歧） |

### 6.2 本方案新增或收紧

1. **对照的两端必须是两个不同 key 的已验证引文。** 现有规则只检查 `pairs` 字段。`pairs` 与正文点名的论文可能不一致：正文点名两篇而 `pairs` 只给一篇会被误杀；`pairs` 给两篇而正文只讲一篇拦不住。是否改为以引文的 key 为准，**待核**（需要先统计真实报告里两者不一致的规模）。
2. **单篇观察不是对照。** 现有实现用丢弃来处理；规范里写明这是定义问题：一条只讲一篇的论断属于该篇的卡片，不属于比较层。
3. **`genuine_disagreement` 的方向要求。** 至少两条引文，来自两个不同 key，且都通过逐字校验。方向相反本身不能机械判定，由 triage 判定；但报告里两条引文必须并排展示，让人能复核。**现已存在**：claim 的 `evidence` 已经并排落在同一条 claim 下（`analysis.py:1910`）。
4. **`insufficient_evidence`、`not_comparable`、`different_perspectives`、`undetermined` 四个裁决必须可达。** 不得在统计或综合论证里被折算成分歧。任一裁决为空的对照必须出现在 `conflicts` 的对应桶里，不得只出现在 warnings 里。
5. **强度只对两种裁决有意义。** `genuine_disagreement` 与 `different_perspectives` 用 0–10；`not_comparable`、`insufficient_evidence`、`undetermined` 的强度必须为 0。不可比不是弱分歧。**现已存在的问题**：`analysis.py:1762` 要求所有类型都给 `strength`，需要收紧。
6. **不得为了让一批文献看起来更连贯而添加关系。** 提案 §29 原文：不要为了增加「跨学科联系」而制造没有证据的关系。落到校验上：跨论文边的两端必须是本批次实际读过的论文 key，且各自带已验证引文；边数不进入任何评分。
7. **维度数与关系数不作为产出指标。** 一批文献全程只产出 `not_comparable` 是合法结果。

## 7. 谁产出，需要什么证据

| 判定项 | 产出方 | 必需证据 | 违反时 |
|---|---|---|---|
| 引文可否作原文事实 | 代码（逐字校验） | 声明的页里能找到该片段 | 丢弃引文，写 warning |
| 页码合法性 | 代码 | 页在证据里真实出现；摘要页为 null | 丢弃引文 |
| 对照是否成立（≥2 篇） | 代码 | 两个不同 key | 丢弃该对照，写 warning |
| 边两端是否在集合内 | 代码 | 两端节点同属一张跨论文图 | 丢弃该边 |
| 裁决与类型的组合合法性 | 代码（§4.3 的表） | — | 降级为 `undetermined` 并记 warning |
| 强度与裁决是否匹配 | 代码 | — | 强度置 0 |
| 未裁决兜底 | 代码 | — | 记 `undetermined`，不折算成分歧 |
| 比较维度 | 模型 | 覆盖度说明；无法比较时直说 | **现已存在**：`analysis.py:1583-1627`，失败退回默认维度并记 warning |
| 对照文本与 `pairs` | 模型 | 至少两篇论文 | 被代码丢弃 |
| 裁决（六值）与类型（七类） | 模型 | 提示词给出的对照、已验证引文、原文页切片 | 非法值落 `undetermined` |
| 方向相反 | 模型判定，报告并排给出引文 | 两条来自不同 key 的引文 | 缺引文时不得判 `genuine_disagreement` |
| 关系类型（§1.1） | 模型 | 两端节点及其证据 | 无证据的边丢弃 |

关系抽取的位置：**单篇层面已实施**（`argument_graph.add_edges()`，stage 名
`paper:relate`），输入是已投影出的节点对，不在自由文本上抽取。
**提案 §16 所说的跨论文关系抽取（S2 Argument Relation Extraction）未实施**：
本轮落地的是篇内边，跨论文关系仍只存在每条对照的 verdict 里。

## 8. 待核

- **关系词表未经真实标注校准。** 与 ADR-019 的词表处境相同：只做了自洽性检查，没有一致率基线前不设准确率阈值。
- **`historiographical` 与 `interpretive` 在摘要级材料下是否可区分**，见 §3.1。
- **六值裁决在现有提示词下能否稳定产出。** 当前提示词只列五个值（`analysis.py:1761`），改提示词后模型的分布未测。
- **`pairs` 与正文点名不一致的规模未统计**，见 §6.2 第 1 条。
- **强度带的两个阈值的来源**（`≥8` / `5–7`）在 `docs/ADR-005.md` §6 有记录，但没有实测校准数据。

## 相关

`docs/ADR-019.md`、`docs/schemas/argument-graph-schema.md`、`docs/schemas/research-profiles.md`、`docs/compliance-remediation.md`、`docs/proposals/AGRA-architecture-upgrade-plan.md`
