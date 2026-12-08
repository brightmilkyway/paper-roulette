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

**尚未做的事**：提案里没有一条已在代码中实施。本轮只落设计文档、许可登记与数据模型，
不改 `analysis.py` 的分析流程。
