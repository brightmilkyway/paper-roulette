# 外部提案存档

这里存放来自项目之外的设计提案。它们不是本项目的架构决策记录（那些在 `docs/ADR-*.md`），
而是提案原文——用来对照「提案当时说了什么」与「我们后来做了什么」。

存档规则：

- **原文不改。** 收到的提案按原样保存，包括其中的事实错误。修正写在 ADR 与核查报告里，
  不在原文上就地修改——否则「提案说了什么」这件事就查不到了。
- **每个提案配一份同名核查。** 提案里关于现有代码的描述必须逐条对照真实仓库核实，
  结论记在 `docs/AGRA-repo-audit.md` 这类文件里，并标注哪些是事实、哪些已经不成立。
- **来源与哈希记在这里。** 提案在项目外产生，必须能回答「这份东西是哪一版」。

## AGRA-architecture-upgrade-plan.md

| 项 | 值 |
|---|---|
| 来源 | `E:\Downloads\Paper_Roulette_AGRA_Architecture_Upgrade_Plan_for_DSH.md` |
| 归档日期 | 2026-12-08 |
| SHA-256 | `6B893F97C4C5E794BB00A4592124509A6F0604F8BC41A3C34A11BF37A227DF4F` |
| 提案自述版本 | v0.1（待评审，非实施授权） |
| 归档时字节数 | 与来源一致（逐字节复制，已核对哈希） |

提案提出的方向是 **AGRA**（Argument-aware and Genre-aware Research Analysis）：
把单篇摘要＋结构化阅读升级为跨学科的知识分析与探索平台，分五层
（L0 文档与证据 / L1 文档画像 / L2 论证分析核心 / L3 研究 Profile / L4 知识综合）。

本轮对它的处理：

1. **核查**（`docs/AGRA-repo-audit.md`）——提案第 19、20 节对 `ledger.py` 与 `analysis.py`
   的描述逐条对照当前代码：哪些符号真实存在、哪些名字对不上、哪些判断与代码实际行为不符。
2. **合规**（`docs/licensing-register.md`、`docs/compliance-remediation.md`）——
   AZ 相关代码与提示词的专项审计，以及第三方论文、仓库、模型、数据集的许可登记。
3. **设计**（`docs/ADR-019.md` 与 `docs/schemas/`）——schema v2 与 Profile 规范初稿。
   提案第 27 节要求「先写 ADR 和 schema」，本轮的产出顺序按此执行。

**实施情况（2026-12-09 更新）**：提案里凡是能落地的部分**都已实施**。
原条目写于 2026-12-08，当时只有设计文档；现在的状态是：

| 提案部分 | 状态 | 落点 |
|---|---|---|
| §9 三轴分类 | 已实施 | `document_profile.py`、`analysis.classify()` |
| §10 DocumentProfile | 已实施 | `document_profile.py` |
| §11 ArgumentGraph（节点/归属） | 已实施 | `argument_graph.py` |
| §11.2 论证关系（边） | 已实施 | `argument_graph.add_edges()`，stage `paper:relate` |
| §11.5 六值缺失状态 | 已实施 | `field_status.py` |
| §12 八个 Profile | 已实施 | `profile_fields.py`、`profile_triggers.py` |
| §15 Screening 扩展 | 已实施 | `analysis._screen()` 的四个新字段 |
| §16 S1 可比性 | 已实施 | `analysis._comparability()` |
| §16 S2–S4、§17 分歧类型 | 已实施 | `relations.py`、合成阶段 S3/S4 |
| §18 Profile 专属评价 | 已实施 | `profile_evaluation.py`、`analysis.evaluate()` |
| §19 ledger 改造 | 已实施 | `ledger.py`（schema v2 + 六值状态） |
| §20 analysis 改造 | 已实施 | 见 `docs/AGRA-repo-audit.md` 逐条 |
| §21 渐进式迁移 | 已实施（读取层） | `migrate.py`；不写回数据 |
| §22–24 验证与评测协议 | 可机械化的部分已实施 | `evaluation_protocol.py`；**语料为空** |
| §29 禁止项 | 已核 | 见本轮核验脚本结论 |

**仍未实施**（都是提案本身没有要求、或本轮明确排除的）：

- 跨论文关系图的独立存储（提案 §1.5 的设计，目前跨论文关系存在每条对照的裁决里）；
- 同时带两个主 Profile（目前是一个主 Profile + 若干模块）；
- 思辨模块的 `counterfactual_reasoning` 等字段；
- 新增 evidence source 类型（`metadata`/`user_note`）；
- 把迁移结果写回数据（读取层已接，不改写历史记录）；
- 跨学科测试语料（40–60 篇），因此没有人工基线，也没有设任何准确率阈值。

提案第 27 节要求的顺序（先核查、先写 ADR 与 schema、先做许可登记）都按原样执行了：
`docs/AGRA-repo-audit.md`、`docs/ADR-019.md`、`docs/schemas/`、
`docs/licensing-register.md`、`docs/compliance-remediation.md`。
