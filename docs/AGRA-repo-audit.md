# AGRA 提案的仓库现状核查

日期：2026-12-08
对照对象：`docs/proposals/AGRA-architecture-upgrade-plan.md`（v0.1）
核查方式：逐条 grep 真实仓库 + 运行测试，不凭提案自述
结论口径：**事实**＝在代码里验证过；**不成立**＝与代码实际行为不符；**待核**＝本轮未能判定

提案第 27 节要求「先检查现有仓库，核实本文件中提到的模块、字段、函数和问题是否与当前分支一致」，
本文就是这一步的产出。核查基于 `main` @ `0d45e03`。

---

## 一、提案提到的符号：存在性核查

| 提案说 | 实际情况 | 判定 |
|---|---|---|
| `ledger.py`（§19） | 存在，765 行 | 事实 |
| `analysis.py`（§20） | 存在，1999 行 | 事实 |
| `PAPER_KINDS`（§20） | 存在于 **`ledger.py:41`**，不在 `analysis.py` | **位置不成立** |
| `FIELD_SPECS`（§20） | 存在于 **`ledger.py:45`**，不在 `analysis.py` | **位置不成立** |
| `AZ_ROLES` 及相关提示词（§20） | 存在于 `analysis.py:55`，7 个角色 | 事实 |
| `STRUCTURE_TASK`（§20） | 存在于 `analysis.py:65` | 事实 |
| `PAPER_HEADINGS`（§20） | 存在于 `analysis.py:32` | 事实 |
| `_portrait_from_ledger()`（§20） | 存在于 `analysis.py:600` | 事实 |
| `_digest()`（§20） | 存在于 `analysis.py:722` | 事实 |
| `ledger_to_analysis_card()`（§20） | 存在于 `ledger.py:614` | 事实 |
| `screen()`（§20） | 存在于 `analysis.py:1323` | 事实 |
| `_synthesize()`（§20） | 存在于 `analysis.py:1529` | 事实 |

**修正**：提案 §20 把 `PAPER_KINDS` 与 `FIELD_SPECS` 列为 `analysis.py` 的改造区域，
它们实际住在 `ledger.py`。这处错位会影响改造范围评估——按提案的说法改 `analysis.py`，
改不到这两个常量。

## 二、提案指出的字段语义问题（§20.1）：**成立，且已修复**

提案说：

> 当前 `_portrait_from_ledger()` 将 `findings` 和 `argument_structure` 作为同一回退字段，写入 `m`；
> 而批量综合提示词又把 `m` 解释为"跨学科迁移"。

核查结果：**提案指的是真实的旧代码，但这段代码在当前分支上已经改掉了。**

- 旧形态确实存在过：`'m': take('findings', 'argument_structure')`，而 `_digest()` 里
  `'m': pick('跨学科迁移')`——同一个 `m` 在两处指两个不同的东西。
- 当前 `analysis.py:653` 仍是 `'m': take('findings', 'argument_structure')`，
  但**批量综合的提示词不再使用 `m`**：`schema_task` 已经改成显式字段描述
  （`analysis.py:1590-1592`：`q 核心问题 / c 理论概念 / o 方法操作化 / a 隐含假设 /
  l 作者自陈局限 / m 跨学科迁移`）。

**所以问题没有完全消失，但性质变了**：`m` 的取值来自 `findings`/`argument_structure`，
提示词却把它讲成「跨学科迁移」。字段名 `m` 仍是多义的，只是当前批次里两处描述**都指向
`_portrait_from_ledger` 的输出**，而 `_digest` 那条旧路径只在卡片没有 ledger 时才走。
「Findings / Argument Structure / Interdisciplinary Transfer 三者被混为一谈」这个判断
**依然成立**，但触发条件比提案描述的窄。

**这是本轮确认仍然要修的一条**，修法与提案 §19 一致：拆成语义明确的独立字段。

## 三、提案声称「保留现有的工程优势」（§20.2）：逐条核查

| 提案说要保留的机制 | 实际状态 | 证据 |
|---|---|---|
| 原文证据重新检索 | 存在 | `_retrieve_for_dimension()` @ `analysis.py:518` |
| 每篇论文公平分配证据预算 | 存在 | `_fair_slices()` @ `analysis.py:689`、`ledger.slice_evidence()` @ 720 |
| 引文逐字验证 | 存在 | `_validated_claims()` @ `analysis.py:313`；验证口径 `normalized_whitespace_exact_substring` |
| 无证据时降级或弃权 | 存在 | `analysis.py:335-337`：source 无有效引文则降为 uncertain |
| 多阶段请求审计 | 存在 | `_audit()` @ `analysis.py:856`；每阶段 stage 名如 `synth:dim:1` |
| 输出截断检测 | 存在 | `analysis.py:934`：`finish_reason == 'length'` 直接拒收，code=`truncated` |
| 请求与 token usage 记录 | 存在 | `usage` 与 `audit` 随结果返回 |
| 不完整结果不采纳 | 存在 | 同上，截断结果抛 `AnalysisError` |

八条全部成立。**提案这一节的判断是准确的**，也是本方案最该照做的一条：
新架构不能破坏这套机制。

## 四、提案未提到、但会影响实施的事实

### 1. 现有分类不是提案说的那个样子（重要）

提案 §9 主张「不再让一个互斥的 `paper_kind` 承担所有分类工作」。实际代码里：

- `PAPER_KINDS = ('theoretical', 'empirical', 'method', 'review', 'unknown')` ——**确实是互斥单选**，
  提案的判断成立。
- 但 `classify_paper()` 的注释明确写了**弃权设计**：「平局，或信号太弱，返回 `'unknown'` ——
  在两个类型之间猜比承认记录没写更糟」（`ledger.py:279-282`）。这与提案 §2.3「不把没找到误判为不存在」
  是同一个思路，**已经实现了一部分**。
- 提案提议的三轴（Document Genre / Knowledge Operation / Evidence Regime）在代码里**完全不存在**，
  `DocumentProfile` 也不存在。这一条是纯新增。

### 2. 缺失状态词表只有两个值，提案要六个（重要）

提案 §11.5 要求统一六种缺失状态（`present` / `not_applicable` / `not_reported` /
`not_found` / `source_incomplete` / `uncertain`）。

实际代码里字段状态只有 **`grounded` / `uncertain` / `no_evidence`** 三值
（`ledger.py:433,436,440`），且**没有区分**「作者没报告」与「我们没读到」——
两者都落到 `no_evidence`。粗判据屏蔽细判据的问题在这里是真实存在的。

补充：`app.py:348` 的 `not_found` 是 **HTTP 404 的错误码**，与提案说的知识状态无关，不能混用。

### 3. `_digest()` 与 `_portrait_from_ledger()` 的双路径

`analysis.py:1583`：`portrait = _portrait_from_ledger(card) or _digest(card)`。
有 ledger 的卡片走前者，没有的走后者，而两条路产出的键不同（`_digest` 缺 `s`/`e`
且有 `'m': pick('跨学科迁移')`）。提案没有提到这条双路径，但 schema v2 迁移**必须处理它**：
只改 `_portrait_from_ledger` 会让旧卡片走 `_digest` 时字段语义再次漂移。

### 4. 测试与 CI 的实际状态（提案把它当作前提，但它当时是坏的）

提案 §27.7 要求「建立测试再实施，对现有功能做回归测试」。核查发现当时**回归测试网是坏的**：

- **CI 从来没有绿过**：GitHub Actions 上 17 次运行全部 failure。
- 两个真实原因：
  1. `pytest tests`（CI 用的命令）不会把工作目录放进 `sys.path`，于是每个测试模块都
     `ModuleNotFoundError: No module named 'paper_roulette'`，7 个模块收集失败。
     `python -m pytest tests` 则正常——这就是本地一直没发现的原因。
  2. `tests/test_vector_cache.py` 里有一条**在任何平台上都不可能通过**的断言：
     它用 `tmp_path` 写文件，又断言这些文件不在系统临时目录下，而 `tmp_path` 本身就在
     系统临时目录里。
- 另有一条只在 CI 失败的界面测试：容器里没有中文字体，词云用回退字体排版，能放下的词变少，
  「词数 > 10」的断言就挂了；在有字体的机器上通过。

**这三条在本轮已修复**（`pyproject.toml` 加 `pythonpath`、重写那条断言、CI 安装 `fonts-noto-cjk`），
修复后本地 `pytest tests -q` 为 **772 passed**。
**意义**：提案里「先建测试再实施」的顺序是对的，但如果照提案直接改 `analysis.py`，
当时没有任何自动化机制会发现改坏了东西。

## 五、结论：提案哪些成立、哪些要改

| 提案的判断 | 判定 |
|---|---|
| 现有分类是互斥单选，应改多轴 | 成立 |
| Toulmin 不应成为强制底层结构 | 成立（当前并未强制，属于预防性约束） |
| 不把「没找到」误判为「不存在」 | 成立，且**当前实现不足**（只有三值状态） |
| 证据溯源是不变量 | 成立，**已实现** |
| 不强行制造跨论文争议 | 成立，**已实现**（`CONFLICT_LABEL` + triage 阶段） |
| 不把不同学科压成一个质量总分 | 成立，**当前未实现跨 Profile 评价，尚无此风险** |
| 控制复杂度、不为每个 Profile 建智能体 | 成立 |
| `findings`/`argument_structure`/`m` 语义混用 | 成立，**仍需修** |
| `PAPER_KINDS`/`FIELD_SPECS` 在 `analysis.py` | **不成立**，在 `ledger.py` |
| 现有八项可靠性机制应保留 | 成立，八条全部验证存在 |
| 批量综合提示词把 `m` 当跨学科迁移 | **部分不成立**，当前仅 `_digest` 路径如此 |

提案中「先写 ADR 和 schema，不要在大规模修改 `analysis.py`」的顺序要求，
在核查后**更值得照做**：数据模型一动，`ledger.py`、`analysis.py`、`app.js`、
`app.py` 四处都要跟着动（`app.js:668` 有一份 `LEDGER_LABELS` 的独立副本）。
