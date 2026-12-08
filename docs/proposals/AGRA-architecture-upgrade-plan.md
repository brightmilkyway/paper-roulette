# Paper Roulette：AGRA 架构升级方案

**面向：** DSH\
**项目：** Paper Roulette\
**文档性质：** 架构设计提案 / 技术评审输入\
**状态：** 待评审，尚非直接实施授权\
**建议版本：** v0.1\
**核心方向：** Argument-aware and Genre-aware Research Analysis（AGRA）

------------------------------------------------------------------------

## 0. 执行摘要

本方案建议将 Paper Roulette
从以论文摘要、结构化阅读和批量比较为主的工具，升级为一个**跨学科学术知识分析与探索平台**。

核心目标不是为每种论文制作一套孤立模板，而是建立一套共同的知识表示基础设施，使系统能够：

1.  识别学术文本的类型、知识生产方式和证据类型；
2.  重建作者如何提出主张、使用证据、组织推理并回应异议；
3.  根据不同研究传统选择适当的分析与评价方法；
4.  在跨论文综合时识别真实的支持、反驳、修正、互补、阐释和不可比关系；
5.  保留每个分析判断到原文的证据溯源。

建议采用五层架构：

-   L0 Document & Evidence Layer
-   L1 Scholarly Document Profile
-   L2 Argument Analysis Core
-   L3 Research Profiles
-   L4 Knowledge Synthesis

本次升级应采用渐进式迁移，不推倒现有分析引擎。优先保留并加强已有的原文证据检索、引文校验、公平证据预算、动态比较维度发现和请求审计机制。

**第一阶段不应急于编写大量新代码。** 应先完成数据模型、Profile
定义、论证图谱规范和许可证登记，再进入实现。

------------------------------------------------------------------------

# Part I. 目标、原则与范围

## 1. 产品目标

Paper Roulette 不应只帮助用户更快读完一篇论文，而应帮助用户理解：

-   作者究竟在进行什么知识活动；
-   作者如何建立自己的主张；
-   作者依赖什么证据和推理；
-   这篇论文贡献了什么；
-   它与其他论文之间存在什么知识关系。

目标能力分为三个层次：

### 1.1 Understand：理解学术知识

识别文本类型、研究问题、知识生产方式、证据制度和研究贡献。

### 1.2 Reconstruct：重建学术论证

将分散在论文中的主张、概念、证据、假设和推理关系组织为可追踪的结构。

### 1.3 Connect：发现知识联系

识别不同论文、学科和研究传统之间的支持、挑战、修正、互补、重新阐释、方法迁移和不可比关系。

## 2. 核心设计原则

### 2.1 不以单一论文分类统摄所有学术文本

一篇论文可能同时是理论研究、规范性论证和解释性研究。分类应当允许多标签和混合类型。

### 2.2 不以单一论证模型统摄所有学术论证

Toulmin 等模型可以作为可选分析适配器，但不应成为所有论文的强制底层结构。

### 2.3 不把"没有找到"误判为"不存在"

必须区分： - 不适用； - 作者未报告； - 在已读取材料中未找到； -
当前来源材料不完整； - 存在歧义； - 确实没有相应信息。

### 2.4 证据溯源是系统不变量

凡被标记为原文支持的判断，都必须能够回到具体来源、页码和原文片段。模型中间文本不得冒充原文证据。

### 2.5 不强行制造跨论文争议

系统必须允许输出： - 真实分歧； - 不同视角； - 互补关系； - 不可比较； -
证据不足； - 暂时无法判断。

### 2.6 不将不同学科压缩成一个质量总分

研究评价必须与研究类型、方法和证据制度相匹配。不要把不同 Profile
的评价结果汇总为虚假的跨学科论文质量排名。

### 2.7 控制系统复杂度

不建议为每一种 Profile
建立独立智能体。优先采用一个编排流程、共享数据模型、按 Profile
路由的任务提示词和评价模块。

------------------------------------------------------------------------

# Part II. 合规与第三方资源使用

## 3. 合规审查的基本边界

本节是产品工程层面的初步合规工作指引，不构成法律意见。所有许可证结论都必须以**实际使用的仓库、版本、commit、文件和依赖**为准，并在发布前复核。

必须区分以下对象：

1.  学术理论和抽象研究方法；
2.  论文中的具体文字、图表、分类表和表达；
3.  开源软件代码；
4.  模型权重；
5.  训练或测试数据集；
6.  第三方依赖及其资源文件；
7.  用户上传的论文和其他材料。

公开可访问、开放获取、GitHub 可见和允许商业使用不是同一概念。

### 3.1 思想与表达

可以基于学术论文中的理论思想、研究问题和抽象方法独立设计产品功能；但不能据此推定可以复制论文中的具体文字、图表、分类表、标注规范、代码或数据。

例如： - 可以研究 Toulmin 的论证理论，并独立设计论证图谱； - 可以研究
Teufel 的 Argumentative Zoning 思路，并独立设计分类体系； -
不应直接复制受限制的标签定义、说明文字、示例或实现代码； -
不应把"方法思想可参考"扩大解释为"原始表达和实现均可复制"。

## 4. 学术来源的初步使用分级

以下分级是初步工程决策，不代替逐项法律复核。

  ----------------------------------------------------------------------------------------------------------------------------------
  来源                    初步状态                            建议
  ----------------------- ----------------------------------- ----------------------------------------------------------------------
  Jaakkola (2020),        已有资料显示论文采用 CC BY          可按 CC BY 条件引用、改编其方法思想和允许使用的材料
  *Designing Conceptual   4.0；仍需核对具体版本和第三方材料   
  Articles*                                                   

  Mertz, Strech & Kahrass 已有资料显示论文采用 CC BY          可按 CC BY 条件使用，保留署名、来源、许可证和改动说明
  (2017) 相关综述方法论文 4.0；仍需核对准确书目信息和版本     

  Grant & Booth (2009),   目前不能仅凭开放访问认定为 CC BY    引用研究结论；独立设计综述类型体系；不直接复制完整分类表、定义和说明
  *A typology of reviews* 或可商业改编                        

  Teufel & Moens (1999)   已有资料显示相关早期 ACL Anthology  不直接把受 NC
  及 Teufel 等人的        论文适用 CC BY-NC-SA                限制的表达、标签定义或代码纳入商业产品；可研究思想并独立实现
  Argumentative Zoning    3.0；必须逐篇核对                   
  研究                                                        

  Toulmin, *The Uses of   图书版权保护                        可以研究和独立实现理论思想；不复制书中具体文字、图表或受保护表达
  Argument*                                                   

  Binder et al. (2022)    已有资料显示 ACL 2016               可按论文许可证条件使用论文材料；代码仓库必须另行检查
  相关 Argumentation      年后论文通常采用 CC BY              
  Mining 论文             4.0；需核对该论文具体页面           
  ----------------------------------------------------------------------------------------------------------------------------------

**执行要求：** `licensing-register.md`
中必须记录每个来源的准确题名、作者、出版年份、DOI/URL、版本、许可证原文、访问日期和允许用途。未确认前不得将其标记为"允许商用"。

## 5. 开源软件与模型的初步登记

以下为前期检查结果，必须在实际采用前重新核对仓库当前版本和依赖：

  --------------------------------------------------------------------------------------------------------------------------
  项目                    前期发现                                      工程建议
  ----------------------- --------------------------------------------- ----------------------------------------------------
  Future-House/PaperQA2   仓库 LICENSE 显示 Apache-2.0                  可在遵守 Apache-2.0 条款的前提下评估复用

  AkariAsai/OpenScholar   代码仓库显示                                  代码与权重分开登记，不得将代码许可证套用到模型权重
                          Apache-2.0；模型权重/基础模型须单独审查       

  stanford-oval/storm     仓库 LICENSE 显示 MIT                         可按 MIT 条款评估复用

  asreview/asreview       仓库 LICENSE 显示 Apache-2.0                  可按 Apache-2.0 条款评估复用

  argdown/argdown         仓库 LICENSE 显示 MIT                         可按 MIT 条款评估复用；字体等附加资源另查

  sensein/synthscholar    前期检查发现 Apache-2.0                       完成版本与依赖复核后再决定
                          LICENSE；需确认仓库身份、当前版本和实际依赖   

  DFKI-NLP/SAM            前期在常见 LICENSE 路径未发现明确许可证       不复制代码；继续检查仓库、包元数据和作者授权情况
  --------------------------------------------------------------------------------------------------------------------------

### 5.1 必须特别处理的例外

-   OpenScholar 的代码许可证不能自动覆盖其基础模型或权重。涉及 Llama 3.1
    的组件必须单独遵守 Meta Llama 3.1 Community License 及相关政策。
-   Argdown 的主仓库许可证不能自动覆盖可选字体、图标和其他第三方资源。
-   Apache-2.0 和 MIT
    允许商业使用，但仍有版权声明、许可证保留、NOTICE、专利授权等具体条件。
-   CC BY 4.0
    允许商业使用和改编，但必须履行署名、来源、许可证和改动说明义务；第三方材料可能另有许可。
-   CC BY-NC-SA
    不能直接作为商业产品复用或改编的授权依据；需要独立实现或取得额外许可。
-   仓库未找到 LICENSE 不等于代码属于公有领域，也不等于可以自由复制。

## 6. 现有 AZ 实现的合规整改

现有实现中存在与 Argumentative Zoning
相关的分类和代码，需要进行一次专项审计。

建议：

1.  暂停扩展现有 AZ 标签体系；
2.  找出所有 AZ 标签、定义、提示词、示例、代码、测试和文档来源；
3.  区分抽象方法思想与复制/改编的具体表达；
4.  对照每篇原始论文的准确许可证；
5.  设计独立的 Argument Analysis Taxonomy；
6.  对现有代码是否需要删除、重写或取得授权作出记录；
7.  必要时由知识产权律师复核。

不能仅凭标签名称相似就断定侵权，也不能仅凭"这是方法"就断定可以直接商业复用。此项应作为正式合规审查任务，而非由工程团队自行作法律结论。

## 7. 用户上传论文与文本挖掘

第三方论文的许可证问题与软件许可证分开处理。

产品需要明确： - 用户上传材料的权利声明和使用授权； -
上传材料是否用于推理、缓存、训练或改进模型； -
第三方模型服务商的数据处理条件； - 原文、图表和全文是否允许再分发； -
是否保留全文、证据片段、摘要和用户笔记； - 出口、删除和数据保留机制； -
论文出版商的 TDM 条款及数据库权利。

**用户能够阅读某篇论文，不自动意味着 Paper Roulette
有权将全文用于商业文本挖掘、训练或再分发。**

------------------------------------------------------------------------

# Part III. 目标架构

## 8. 五层架构

``` text
L4  Knowledge Synthesis
    - Single-paper report
    - Literature screening
    - Cross-paper comparison
    - Research synthesis
    - Research gap and knowledge connection

L3  Research Profiles
    - Empirical
    - Qualitative / Mixed Methods
    - Theoretical / Conceptual
    - Philosophical / Normative
    - Interpretive / Humanities
    - Historical / Archival
    - Literature Review / Synthesis
    - Methods / Models / Resources
    - Optional compositional modules

L2  Argument Analysis Core
    - Argument units
    - Argument relations
    - ArgumentGraph
    - Attribution and epistemic status
    - Evidence linkage

L1  Scholarly Document Profile
    - Document genre
    - Knowledge operation
    - Evidence regime
    - Research question and structure

L0  Document & Evidence Layer
    - Metadata
    - PDF / full text
    - Page-level evidence
    - Quotes and source provenance
    - Parsing coverage and audit
```

### L0 · Document & Evidence Layer

负责文档解析、元数据、全文、页码、证据片段、来源追踪和材料覆盖范围。

### L1 · Scholarly Document Profile

负责识别文档类型、知识生产方式、证据制度、研究问题和论证结构。

### L2 · Argument Analysis Core

负责识别论证单元、论证关系和论证图谱。

### L3 · Research Profiles

负责针对不同研究传统加载专门的字段、分析流程和评价标准。

### L4 · Knowledge Synthesis

负责单篇报告、文献筛选、跨论文比较、知识综合和研究缺口分析。

------------------------------------------------------------------------

# Part IV. 统一分类体系与数据模型

## 9. 三个相互独立的分类轴

不再让一个互斥的 `paper_kind` 承担所有分类工作。

### 9.1 Document Genre：文本类型

回答"作者写的是什么文本？"

例如： - Research Article - Review Article - Essay - Book Chapter -
Conference Paper - Dissertation - Research Report - Method / Resource
Paper

### 9.2 Knowledge Operation：知识活动

回答"作者正在进行什么知识活动？"

例如： - Empirical Testing - Interpretation - Theory Construction -
Theory Synthesis - Conceptual Analysis - Normative Argument - Historical
Explanation - Method Development - Evidence Synthesis - Formal
Derivation - Speculative Reasoning

### 9.3 Evidence Regime：证据制度

回答"作者依据什么建立主张？"

例如： - Empirical - Experimental - Statistical - Interview /
Observational - Textual - Archival - Historical - Conceptual - Formal /
Mathematical - Computational - Mixed

三个分类轴允许多标签，并分别记录置信度、依据和是否需要人工确认。

## 10. DocumentProfile 建议结构

以下为概念性 schema，具体字段类型由实现阶段确定：

``` json
{
  "schema_version": "2.0",
  "document_id": "PAPER_KEY",
  "document_genres": [
    {
      "label": "research_article",
      "confidence": 0.92,
      "evidence": []
    }
  ],
  "knowledge_operations": [
    {
      "label": "theory_construction",
      "confidence": 0.86,
      "evidence": []
    }
  ],
  "evidence_regimes": [
    {
      "label": "conceptual",
      "confidence": 0.94,
      "evidence": []
    }
  ],
  "research_profiles": [
    {
      "profile": "theoretical_conceptual",
      "confidence": 0.88,
      "status": "provisional"
    }
  ],
  "coverage": {
    "metadata": true,
    "abstract": true,
    "full_text": true,
    "pages_read": 18,
    "total_pages": 18
  }
}
```

注意： - 分类应允许多个结果； - 置信度不是客观真值； - 低置信度时允许
abstain / unknown； - 题录阶段的分类必须标记为 provisional； -
不得把仅凭标题摘要推断的分类伪装成全文分析结果。

## 11. Argument Analysis Core：ArgumentGraph

### 11.1 论证节点

初步节点类型：

  Node type        含义
  ---------------- ------------------
  Claim            核心主张
  Subclaim         子主张
  Premise          前提
  Evidence         支持材料
  Concept          概念或定义
  Assumption       假设
  Inference        推理过程
  Objection        异议或反对意见
  Counterexample   反例
  Qualification    适用范围或限定
  Interpretation   阐释或解释性判断
  Conclusion       结论
  Contribution     知识贡献

并非每篇论文都必须具有所有节点。

例如，理论建构论文可能主要包含 Concept、Assumption、Inference 和
Claim，而不具有经验性 Evidence 节点。

### 11.2 论证关系

初步关系词表：

  Relation       含义
  -------------- ----------
  supports       支持
  challenges     挑战
  rebuts         反驳
  qualifies      限定
  defines        定义
  interprets     阐释
  derives_from   推导自
  instantiates   具体体现
  responds_to    回应
  extends        扩展
  refines        修正
  reinterprets   重新阐释
  reframes       重新界定
  synthesizes    综合
  complements    互补
  analogizes     类比迁移

`not_comparable`
不应作为普通论证边，而应成为跨论文比较中的独立裁决状态。

### 11.3 节点溯源

每个节点应记录： - `id` - `type` - `text` - `attribution` -
`epistemic_status` - `evidence` - `confidence` - `profile_context`

示例：

``` json
{
  "id": "claim_001",
  "type": "claim",
  "text": "作者的核心主张",
  "attribution": "author",
  "epistemic_status": "explicit",
  "confidence": 0.91,
  "evidence": [
    {
      "key": "PAPER_KEY",
      "page": 5,
      "quote": "Verbatim quotation",
      "source": "pdf",
      "verified": true
    }
  ]
}
```

### 11.4 Attribution 与 Epistemic Status 必须分开

`attribution` 回答"是谁提出的？"： - author - cited_author - reviewer -
system_synthesis - unknown

`epistemic_status` 回答"这是何种知识状态？"： - explicit - inferred -
uncertain - disputed - not_reported

不能把 AI 的推断伪装成作者明确陈述。

### 11.5 信息缺失状态

建议统一使用：

  Status              含义
  ------------------- ----------------------
  present             找到了相应信息
  not_applicable      对该研究类型不适用
  not_reported        作者未报告
  not_found           在已读取材料中未找到
  source_incomplete   当前材料不足以判断
  uncertain           存在歧义

------------------------------------------------------------------------

# Part V. Research Profiles

## 12. 第一版八个核心 Profile

Profile 不是互斥的论文类型。系统可以选择一个主
Profile，并组合一个或多个辅助模块。

### P1 · Empirical Research

适用于实验研究、调查研究、定量实证研究等。

分析字段： - Research Question / Hypotheses - Research Design - Sample /
Data - Operationalization / Measurement - Analysis Method - Results -
Alternative Explanations - Validity / Robustness - Scope and Limitations

### P2 · Qualitative & Mixed Methods

分析字段： - Research Setting - Participants / Cases - Sampling - Data
Collection - Coding / Analysis Procedure - Researcher Reflexivity -
Themes / Mechanisms / Interpretations - Trustworthiness - Methodological
Limitations

### P3 · Theoretical & Conceptual Research

分析字段： - Problematization - Core Concepts and Definitions -
Theoretical Sources - Theory Synthesis / Modification - Typology /
Model - Propositions and Conceptual Relations - Assumptions - Scope
Conditions - Counterexamples / Limitations

可参考 Jaakkola
的概念论文设计思路，但不能把某一篇论文中的分类视为理论研究的全部类型。

### P4 · Philosophical & Normative Research

分析字段： - Philosophical Question - Existing Positions - Basic
Premises - Conceptual Distinctions - Normative Principles - Thought
Experiments - Counterexamples - Objections / Rebuttals - Argument
Validity - Scope and Implications

### P5 · Interpretive & Humanities Research

分析字段： - Research Object / Textual Materials - Close Reading -
Formal / Rhetorical / Narrative / Semantic Analysis - Historical and
Cultural Context - Theoretical Perspective - Competing Interpretations -
Interpretive Claims - Textual Evidence - Contribution and Limitations

文学文本中的证据不能简单等同于实验数据。文本证据与解释性推理必须分开。

### P6 · Historical & Archival Research

分析字段： - Historical Question - Sources and Provenance - Source
Criticism - Chronology - Historical Context - Continuity /
Discontinuity - Causal Explanation - Historiographical Debate -
Alternative Narratives - Scope and Limitations

### P7 · Literature Review & Knowledge Synthesis

先识别综述类型，再决定具体分析程序。

可能类型包括： - Narrative Review - Critical Review - Systematic
Review - Scoping Review - Integrative Review - Realist Review - Umbrella
Review - Meta-analysis - Qualitative Evidence Synthesis - Rapid Review

需要根据综述类型选择检索、筛选、纳入标准、分析单位、质量评价和综合方法。

### P8 · Methods, Models & Resources

分析字段： - Problem Addressed - Design Principles - Method / System
Architecture - Implementation - Validation - Benchmark -
Reproducibility - Applicability - Limitations

## 13. 可组合的附加研究模块

以下不一定需要成为独立 Profile：

### Formal Research

适用于数学证明、形式逻辑、形式语义学等： - Definitions - Axioms -
Propositions - Proofs - Corollaries - Counterexamples - Formal
Assumptions

### Speculative / Futures Research

适用于思辨研究、未来研究、反事实研究和设计虚构： - Scenario
Assumptions - Possibility Space - Normative Vision - Counterfactual
Reasoning - Speculative Claims - Conditions and Implications

------------------------------------------------------------------------

# Part VI. 产品功能改造

## 14. 单篇论文分析

保留统一报告骨架，但内容根据 Profile 动态生成。

每篇论文至少回答五个问题：

1.  这篇论文究竟在做什么？
2.  作者如何推进论证？
3.  作者依据什么建立自己的主张？
4.  这篇论文贡献了什么？
5.  它的结论受到什么条件限制？

随后加载对应 Profile 的专属模块。

例如： - 哲学论文不必强制出现"实验设计"； -
文学研究论文不必强制出现"样本量"； -
理论建构论文不应因为没有实验数据而被判定为方法缺失。

结构重建不应强制要求固定数量的论证步骤。文章可能只有两个主要步骤，也可能有复杂层级和分支。

## 15. 论文筛选（Screening）

现有 `screen()`
已能根据标题和摘要筛选论文，并提示摘要缺失造成的判断限制。建议保留这一边界。

新增输出： - `likely_research_profile` - `knowledge_contribution` -
`argumentative_approach` - `research_relevance`

保留： - `fit` - `caution` - `rejected_note` - `reviewed` - `warnings`

必须标记：Profile
和论证方式在筛选阶段只是基于题录、摘要的初步判断，不能冒充全文分析。

## 16. 批量综合（Batch Synthesis）

建议将现有流程整理为五个逻辑阶段：

### S0 · Profile Normalization

统一各篇论文的： - Document Genre - Knowledge Operation - Evidence
Regime - Research Profile - Coverage

### S1 · Comparability Analysis

判断论文之间哪些对象、问题、概念和证据可以比较，哪些不能。

比较维度应从论文内容中动态发现，不应使用固定的空壳标题。

### S2 · Argument Relation Extraction

识别跨论文的： - Support - Challenge - Rebuttal - Extension -
Refinement - Reinterpretation - Complementarity - Analogy / Transfer

### S3 · Epistemic Evaluation

根据研究 Profile 选择评价维度，评价证据与推理的充分性。

不要对所有研究类型无条件使用 GRADE-CERQual。

### S4 · Research Synthesis

输出： - 综合论证； - 知识联系； - 真实争议； - 不可比之处； -
证据不足； - 潜在研究缺口； - 可进一步验证的研究假设。

## 17. 跨论文分歧分类

初步分类：

  类型                             含义
  -------------------------------- ----------------
  Empirical disagreement           实证结果分歧
  Conceptual disagreement          概念分歧
  Interpretive disagreement        阐释分歧
  Normative disagreement           规范性立场分歧
  Explanatory disagreement         解释竞争
  Methodological disagreement      方法论分歧
  Historiographical disagreement   史学解释分歧

同时必须区分： - Genuine disagreement - Different perspectives -
Complementary findings - Not comparable - Insufficient evidence -
Undetermined

------------------------------------------------------------------------

# Part VII. 评价体系

## 18. Profile-specific Evaluation

  Profile               主要评价维度
  --------------------- ----------------------------------------------
  Empirical             设计质量、测量效度、稳健性、偏差风险
  Qualitative           过程透明度、反身性、证据充分性、解释可信度
  Theoretical           概念清晰度、理论一致性、推论有效性、适用范围
  Philosophical         前提合理性、逻辑连贯性、反例处理、规范论证
  Interpretive          文本依据、语境充分性、解释连贯性、替代解释
  Historical            史料可靠性、来源批判、历史语境、因果解释
  Review                检索透明度、纳入标准、综合方法与问题的匹配
  Methods / Resources   方法有效性、验证质量、可复现性、适用边界

GRADE、CERQual、RoB 2
等评价工具可以保留为特定场景下的插件，但必须记录其适用条件。

不要把不同 Profile 的评价结果压缩为一个跨学科总分。

------------------------------------------------------------------------

# Part VIII. 对现有代码的改造建议

## 19. `ledger.py`

建议优先处理：

-   新增 `DocumentProfile`；
-   新增 `ArgumentGraph`；
-   新增 `EvidenceRecord`；
-   将 research question、findings、argument
    structure、contribution、limitations 和 interdisciplinary transfer
    分开；
-   引入统一的信息缺失状态；
-   保留旧字段兼容读取；
-   新增 `schema_version = "2.0"`。

不要在迁移过程中丢失旧卡片的证据和来源信息。

## 20. `analysis.py`

需要审查和改造的区域：

  ----------------------------------------------------------------------------
  现有部分                            建议方向
  ----------------------------------- ----------------------------------------
  `PAPER_KINDS`                       改为多轴 Profile 分类

  `FIELD_SPECS`                       通用字段与 Profile 专属字段组合

  `AZ_ROLES` 及相关提示词             专项合规审查后，采用独立设计的分类体系

  `STRUCTURE_TASK`                    允许层级、分支和任意合理步骤数

  `PAPER_HEADINGS`                    通用报告骨架 + 动态 Profile 模块

  `_portrait_from_ledger()`           使用显式字段，不再使用多义缩写

  `_digest()`                         与统一 schema 对齐

  `ledger_to_analysis_card()`         保留论证结构、发现和迁移的独立语义

  `screen()`                          增加 Profile 和知识贡献初步识别

  `_synthesize()`                     引入 Profile
                                      normalization、comparability 和 relation
                                      extraction
  ----------------------------------------------------------------------------

### 20.1 已发现的字段语义问题

当前 `_portrait_from_ledger()` 将 `findings` 和 `argument_structure`
作为同一回退字段，写入 `m`；而批量综合提示词又把 `m`
解释为"跨学科迁移"。

这会导致： - Findings； - Argument Structure； - Interdisciplinary
Transfer

在不同阶段被混为一谈。

应使用语义明确的独立字段，禁止通过多义缩写传递研究信息。

### 20.2 保留现有的工程优势

以下机制应尽量保留： - 原文证据重新检索； - 每篇论文公平分配证据预算； -
引文逐字验证； - 无证据时降级或弃权； - 多阶段请求审计； -
输出截断检测； - 请求和 token usage 记录； - 不完整结果不采纳。

不要为了新架构而破坏这些已经建立的可靠性机制。

------------------------------------------------------------------------

# Part IX. 迁移与验证

## 21. 兼容性与迁移

建议采用渐进式迁移：

1.  新增 schema v2，不立即删除旧 schema；
2.  建立旧字段到新字段的迁移映射；
3.  对无法可靠映射的字段标记 `unknown` 或 `needs_review`；
4.  保留原始 Ledger 和证据记录；
5.  为旧卡片建立兼容读取层；
6.  新分析结果写入 v2；
7.  在迁移验证完成后，再考虑移除旧字段。

禁止静默丢弃旧字段或把不确定的历史信息自动补成确定值。

## 22. 跨学科测试集

建议第一轮准备 40--60 篇拥有明确使用权限、且能够取得完整文本的论文。

覆盖： - 自然科学； - 定量社会科学； - 定性社会科学； - 哲学； -
文学研究； - 历史研究； - 理论建构； - 不同类型的文献综述； -
方法与资源论文； - 思辨与未来研究。

测试语料优先采用 CC BY、CC0 或其他明确允许相应用途的材料。

不得仅因论文可公开下载，就将其自动加入商业测试语料。

## 23. 验收指标

  指标           验收要求
  -------------- -----------------------------------------
  Profile 识别   支持多标签、混合类型和低置信度弃权
  论证单元提取   不混淆摘要、作者主张、发现和 AI 推断
  证据溯源       所有 source 类型论断均可回到原文核验
  论证关系       能识别支持、反驳、修正、阐释等关系
  批量综合       不强行制造争议，不将不可比当成分歧
  跨学科适用性   不同 Profile 不被强制填入同一套方法字段
  数据迁移       旧卡片不丢失证据和原始信息
  审计能力       关键模型调用、版本、结果和警告可追踪

建议把以下设为机械性发布门槛： - 所有标记为 `source`
的论断必须具有通过校验的证据； - 不允许引用不存在的论文 key 或页码； -
schema 校验必须通过； - 输出截断不得被当作完整结果采纳； -
低覆盖率材料必须在报告中显式说明。

具体准确率、F1
等阈值应在建立人工评估基线后确定，不宜在没有基线的情况下随意设定。

## 24. 人工评估

建议对分层抽样的结果进行人工核验，重点检查：

-   Profile 是否合理；
-   Claim 是否忠实于作者；
-   Evidence 是否真正支持 Claim；
-   Argument Relation 是否误判；
-   AI inference 是否被误标为作者观点；
-   不可比关系是否被错误解释成分歧；
-   Profile-specific evaluation 是否适用。

应记录错误类型、严重程度和修正结果，而不只是给报告打一个总体分数。

------------------------------------------------------------------------

# Part X. 实施顺序与交付物

## 25. 推荐实施顺序

### Phase 0 · 合规与现状审计

任务： - 核对现有 AZ 相关代码和提示词； - 建立第三方许可证登记表； -
检查模型权重、数据集和依赖； - 确认用户上传论文的处理边界； -
形成合规风险清单。

交付： - `licensing-register.md` - `compliance-remediation.md`

### Phase 1 · 统一数据模型

任务： - 设计 DocumentProfile； - 设计 ArgumentGraph； - 设计
EvidenceRecord； - 定义缺失状态和归属状态； - 设计 schema v2； -
制定迁移规则。

交付： - `argument-graph-schema.md` - `document-profile-schema.md` -
`evidence-model.md` - `migration-plan.md`

### Phase 2 · Profile 规范

任务： - 定义八个核心 Profile； - 定义通用字段与专属字段； - 定义
Profile 组合规则； - 定义分类置信度和弃权策略。

交付： - `research-profiles.md` - `profile-routing-spec.md`

### Phase 3 · 单篇分析升级

任务： - 接入 Profile； - 建立 ArgumentGraph 提取； - 重构结构识别； -
保留证据核验； - 改造报告生成。

### Phase 4 · 批量综合升级

任务： - Profile normalization； - Comparability analysis； - Argument
relation extraction； - Profile-specific evaluation； - Research
synthesis。

### Phase 5 · Screening 和产品界面

任务： - 扩展筛选输出； - 展示初步 Profile； -
区分题录推断和全文分析； - 展示证据与论证关系； -
保持用户可理解的报告结构。

### Phase 6 · 跨学科验证与发布

任务： - 建立测试语料； - 人工抽查； - 运行回归测试； - 检查迁移结果； -
完成许可证复核； - 发布版本说明。

## 26. 建议先完成的设计文档

在开始大规模代码修改前，优先完成：

  文件                                  主要内容
  ------------------------------------- ------------------------------------
  `ADR-004-argument-analysis-core.md`   核心架构决策及其理由
  `argument-graph-schema.md`            论证图谱的数据结构
  `document-profile-schema.md`          三轴分类及 Profile 表示
  `research-profiles.md`                八个 Profile 和附加模块
  `evidence-model.md`                   证据、溯源和信息状态规范
  `cross-paper-relations.md`            跨论文关系与分歧分类
  `licensing-register.md`               论文、代码、模型、数据和依赖许可证
  `evaluation-protocol.md`              跨学科测试集和验收方法
  `migration-plan.md`                   旧版 Ledger 和分析卡片迁移方案

------------------------------------------------------------------------

# Part XI. 给 DSH 的执行要求

## 27. 本轮工作边界

本文件是一份架构提案，不要求立即照单全收或一次性重写系统。

请按以下顺序工作：

1.  **先检查现有仓库。**
    核实本文件中提到的模块、字段、函数和问题是否与当前分支一致。
2.  **标记事实与建议。**
    区分已经存在的实现、待确认的现状和本方案提出的新设计。
3.  **先写 ADR 和 schema。** 不要在数据模型尚未确定时直接大规模修改
    `analysis.py`。
4.  **完成许可证登记。**
    不得把"公开可访问"当成"允许商用"；不确定的项目标记为待核查。
5.  **提出迁移方案。** 保留旧数据、证据和审计信息。
6.  **设计最小可行实现。**
    优先打通一条端到端流程，不要同时引入过多智能体或复杂服务。
7.  **建立测试再实施。**
    对现有功能做回归测试，防止新架构破坏已经可靠的证据校验和批量综合机制。

## 28. DSH 首轮需要提交的结果

首轮不要求完成代码实现。请提交：

-   对现有仓库的架构现状核查；
-   本方案中需要修正的事实或技术判断；
-   `ADR-004` 初稿；
-   schema v2 初稿；
-   Profile 规范初稿；
-   AZ 相关代码与许可证专项审查报告；
-   旧数据迁移方案；
-   Phase 1--6 的依赖关系和工作量估算。

## 29. 不应做的事情

-   不要直接复制 Teufel 等受 NC 条款限制的具体分类表达或代码；
-   不要把代码仓库许可证套用到模型权重；
-   不要把所有论文强制归入一个互斥类别；
-   不要把 Toulmin 模型强制应用于所有学科；
-   不要把所有研究都套入 GRADE-CERQual；
-   不要把作者未报告、材料未覆盖和研究不适用混为一谈；
-   不要将 AI 推断标记为作者明确主张；
-   不要为了增加"跨学科联系"而制造没有证据的关系；
-   不要在 schema 和迁移方案确定之前大规模重写现有代码；
-   不要为了实现 Profile 而创建大量相互独立的智能体。

------------------------------------------------------------------------

# 最终目标

Paper Roulette 不应只是一个多模板论文阅读工具。

它应该逐渐成为一个能够：

1.  理解学术文本正在进行何种知识活动；
2.  重建作者如何组织主张、证据和推理；
3.  根据不同研究传统进行适当评价；
4.  发现跨论文、跨学科的知识关系；
5.  保留从分析结果回到原文的完整证据路径；

的跨学科学术知识分析与探索平台。

**设计原则：不是让所有论文变得可以用同一套方法分析，而是让不同论文都能进入同一个可以相互连接、比较和探索的知识环境。**
