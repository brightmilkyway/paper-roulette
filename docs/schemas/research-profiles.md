# 研究 Profile（Research Profiles）

状态：**Profile 的字段集、不适用字段与评价维度均已实施**
（`paper_roulette/profile_fields.py`、`profile_triggers.py`、`profile_evaluation.py`，
2026-12-09）
日期：2026-12-08（2026-12-09 更新实施状态）

本文定义八个核心 Profile、两个可组合模块，以及每个 Profile 的分析字段、评价维度与不适用字段。
`ledger.py` 的旧 `PAPER_KINDS` 仍在，用来决定四类旧记录回落到哪个 Profile；
Profile 决定字段集，见下文第 4 节。

**与本文原稿的一处口径差异**：本文用 `p1_empirical` 这类键，代码里用
`empirical`。以代码为准（`document_profile.PROFILES`）。

**实施情况**：Profile → 字段集的映射、模块附加字段、不适用字段的登记都已落地；
75 个 Profile 字段全部有本地抽取规则（`profile_triggers.covered()` 为空表示无遗漏）。
评价维度尚未接。

---

## 1. 与现有分类的关系

现状（`ledger.py:41`、`classify_paper()`）：

```python
PAPER_KINDS = ('theoretical', 'empirical', 'method', 'review', 'unknown')
```

一个值，互斥，`unknown` 表示信号不足。`classify_paper()` 已经带弃权设计（平局或信号太弱
返回 `unknown`），这一点保留。

要改的有三处：

1. 分类拆成三个独立轴——Document Genre（文本类型）、Knowledge Operation（知识活动）、
   Evidence Regime（证据制度），各自多标签，各自带依据与置信度。轴的完整词表属
   `docs/schemas/document-profile-schema.md` 的范围。
2. Profile 是 Knowledge Operation 轴上的分层结果。一篇论文可以有一个主 Profile，
   也可以同时带第二个 Profile 或若干模块。
3. Profile 决定抽取哪些字段、套用哪些评价维度，**不决定报告骨架**。报告结构跟随论文
   自己的论证，没有固定模板；Profile 只决定在报告主干之外附加哪些模块，以及用什么
   判据评价这篇论文的知识活动。

Profile 的分析字段是账本字段在 schema v2 的扩充，带 `value` / `status` / `evidence`
三件套，落在同一份 ledger 里。本项目不维护第二份事实源，Profile 不另建一套存储。

---

## 2. Profile 不是互斥的论文类型

- 一篇论文有一个主 Profile，可以有若干个同时成立的其他标签，每个标签带自己的置信度
  与依据。
- 两个模块（§5）不单独作为主 Profile。它们描述论文某一层推理的形态，与主 Profile 组合。
- 混合类型在语料中常见，路由规范必须处理，见 `profile-routing-spec.md` 第 6 节。
- 多标签必须逐标签记置信度。一个"综合置信度"字段没有用处——它把两个独立判断压成
  一个数字，读者无法知道哪一个不可靠。
- 低置信度、轴间冲突、材料不足时允许弃权。弃权不是这套结构的例外情况，见
  `profile-routing-spec.md` 第 4 节。

---

## 3. 许可说明

本文件的 Profile 划分、字段清单与评价维度由本项目独立撰写。分组依据是两个可直接观察的
问题——论文在做什么知识活动、依靠什么材料成立主张。本文没有采用任何现有分类表的标签集、
定义、说明文字或示例。

相关的许可事实（细节见 `docs/compliance-remediation.md`）：

- Teufel, Carletta & Moens (1999)、Teufel & Moens (2000)、Teufel et al. (2009) 三篇
  Argumentative Zoning 论文为 **CC BY-NC-SA 3.0**，含 NonCommercial 条款。本项目仓库是
  Apache-2.0，允许商用，两者冲突。**任何分类体系都必须独立设计**，不得复用其标签集、
  释义、示例、标注规范或分类表。
- ACL 的规则以 2016 年为界（之前 CC BY-NC-SA 3.0，之后 CC BY 4.0），同一作者不同年份的
  论文许可不同，必须逐篇核，不能按作者核。
- Grant & Booth (2009) 无开放许可（`docs/licensing-register.md` 第三节）。本文第 4 节 P7 的
  综述类型清单是方法学上的通用表述，不是该文分类表的复制。对外材料若要引用综述类型学，
  仍须先核原文。
- 本文不对任何来源下"可以商用"的结论。许可状态以 `docs/licensing-register.md` 登记的
  原文与访问日期为准。

---

## 4. 八个核心 Profile

每个 Profile 给四项：适用情形、分析字段、评价维度、容易被强加而其实不适用的字段。
最后一项的作用是防止一种常见错误——把某个 Profile 的字段表当成所有论文的清单，
于是理论论文因为"没有实验设计"被判定为方法缺失。

字段键用英文小写下划线，与账本字段命名一致；中文是该键在报告里的显示名。

### P1 · 实证研究（`p1_empirical`）

**适用情形。** 以实验、调查、观察或既有数据的测量结果检验假设或回答可操作化的研究问题。
典型形式：实验研究、调查研究、定量实证研究、准实验研究。

**分析字段。**
- `research_question` / `hypotheses`：研究问题与假设，以及假设是否可证伪
- `research_design`：设计类型、对照或比较结构
- `sample_data`：样本或数据来源、规模、抽取方式
- `operationalization`：构念如何变成可测变量
- `analysis_method`：统计或计量方法
- `results`：主要结果，含效应量与不确定区间（作者报告了才填）
- `alternative_explanations`：作者自己提出的替代解释
- `validity_robustness`：效度、稳健性检查、敏感性分析
- `scope_limitations`：结论的适用范围与作者承认的限制

**评价维度。** 设计质量、测量效度、稳健性、偏差风险。

**容易被强加、其实不适用的字段。**
- 研究者的反身性陈述（`researcher_reflexivity`）：这是定性研究对研究者位置的要求，
  定量设计中不适用。
- 史料来源批判（`source_criticism`）：不适用。
- 理论原创性单独成项：理论贡献在本 Profile 里通过 `research_question` 与
  `alternative_explanations` 体现，不需要一个独立的"新理论"字段。

### P2 · 定性与混合方法研究（`p2_qualitative_mixed`）

**适用情形。** 以访谈、参与观察、文本或影像资料、个案等材料解释意义、过程与机制的研究；
以及在同一研究中结合定性与定量材料的混合设计。

**分析字段。**
- `research_setting`：研究场域与时段的交代
- `participants_cases`：参与者或个案，以及选择它们的理由
- `sampling`：抽样策略（目的性、理论性、滚雪球等）
- `data_collection`：资料收集方式与工具
- `coding_procedure`：编码或分析程序，含分析单位
- `researcher_reflexivity`：研究者位置及其对材料与解释的影响
- `themes_mechanisms`：主题、机制或解释性发现
- `trustworthiness`：可信性的建立方式（成员核对、多重来源、审计轨迹等）
- `methodological_limitations`：方法层面的限制

**评价维度。** 过程透明度、反身性、证据充分性、解释可信度。

**容易被强加、其实不适用的字段。**
- 统计效应量与置信区间：个案与目的性抽样不支持这种推断。
- 统计效力分析（power analysis）与"样本量是否足够"的功效判据：定性研究的样本规模
  由理论饱和或个案逻辑决定，用功效标准衡量是判据错位。
- 双盲与随机化：多数定性设计不存在这两个环节。
- "可重复实验"式的复现要求：定性研究的复现含义是过程可追踪，不是同条件重跑。

### P3 · 理论与概念研究（`p3_theoretical_conceptual`）

**适用情形。** 以概念的重建、区分、整合或模型提出为主要工作，不以检验经验假设为主要目的。
典型形式：概念论文、理论建构、类型学与框架提出、理论综合与修正。

**分析字段。**
- `problematization`：为什么现有概念不够用
- `core_concepts_definitions`：核心概念与定义
- `theoretical_sources`：所依赖的理论来源，以及来源被如何使用
- `theory_synthesis_modification`：综合或修改了什么
- `typology_model`：提出的类型学、模型或框架
- `propositions`：命题与概念间关系
- `assumptions`：论证所依赖但未明说的前提
- `scope_conditions`：这一理论在什么条件下成立
- `counterexamples_limitations`：反例与作者承认的限制

**评价维度。** 概念清晰度、理论一致性、推论有效性、适用范围。

**容易被强加、其实不适用的字段。**
- 实验设计与样本量：本 Profile 不以经验检验为工作方式。缺这两个字段不是方法缺失。
- 编码程序：没有原始定性材料时不适用。
- 稳健性检验与统计显著性：不适用。
- 概念论文设计思路可以研究，但**不得把某一篇论文提出的分类当成理论研究的全部类型**
  （AGRA 提案 §12 的判断，本项目接受这一条）。

### P4 · 哲学与规范研究（`p4_philosophical_normative`）

**适用情形。** 以概念分析、前提审查、逻辑检验或规范论证推进哲学问题；或以哲学论证支撑
规范性主张（应当如何）。典型形式：哲学论文、伦理学与规范理论、概念分析。

**分析字段。**
- `philosophical_question`：哲学问题，以及它为何是一个问题
- `existing_positions`：既有立场及各自理由
- `basic_premises`：论证的基本前提
- `conceptual_distinctions`：作出的概念区分
- `normative_principles`：规范性原则及其来源
- `thought_experiments`：思想实验及它们承担的工作
- `counterexamples`：反例与作者对反例的处理
- `objections_rebuttals`：异议与回应
- `argument_validity`：推理形式是否有效、前提是否被支持
- `scope_implications`：结论的适用范围与后果

**评价维度。** 前提合理性、逻辑连贯性、反例处理、规范论证的辩护程度。

**容易被强加、其实不适用的字段。**
- 实验设计：本 Profile 从不做实验。**哲学论文不必出现实验设计。**
- 样本量与统计检验：不适用。
- 思想实验被当作经验数据：思想实验承担的是概念后果的推演，不是测量结果。把它填进
  `sample_data` 会改变它的性质。
- 文献覆盖度当作唯一标准：哲学论证的成立与否不由引用数量决定。

### P5 · 阐释与人文研究（`p5_interpretive_humanities`）

**适用情形。** 以文本、影像、表演、作品等为主要对象，通过细读与分析提出解释性判断。
典型形式：文学研究、文化研究、艺术与媒介研究、修辞与叙事分析。

**分析字段。**
- `research_object_materials`：研究对象与材料范围（版本、选集、语料的边界）
- `close_reading`：细读的落点
- `formal_rhetorical_analysis`：形式、修辞、叙事、语义层面的分析
- `historical_cultural_context`：历史与文化语境的引入方式
- `theoretical_perspective`：所依据的理论视角及其被使用的程度
- `competing_interpretations`：既有的竞争性解释
- `interpretive_claims`：解释性主张
- `textual_evidence`：文本依据（引文与页码）
- `contribution_limitations`：贡献与解释的限度

**评价维度。** 文本依据、语境充分性、解释连贯性、对替代解释的处理。

**容易被强加、其实不适用的字段。**
- 样本量：**文学研究不必报样本量。**"文本数"与统计样本不是同一件事；若作者自设语料
  范围，记在 `research_object_materials`，不放进 `sample_data`。
- 编码者间一致性系数：本 Profile 的判断单位是解释，不是标注。
- 操作化定义：把"反讽"操作化成可测变量不是这类研究的义务。
- 统计显著性与可重复实验：不适用。
- 文本证据与解释性推理要分开记。引文支持的是"文本里有什么"，解释性主张是作者对这一
  判断的推进，两者在账本里是两条记录。

### P6 · 历史与档案研究（`p6_historical_archival`）

**适用情形。** 以史料、档案、实物或既有记述为材料，重建过去的状况、过程或解释其变化。
典型形式：史学论文、档案研究、思想史与制度史、考据。

**分析字段。**
- `historical_question`：历史问题及其时间与空间边界
- `sources_provenance`：史料清单、来源与存佚情况
- `source_criticism`：史料的可靠性、生成情境与偏见
- `chronology`：时间线及关键节点的确定依据
- `historical_context`：语境的重建
- `continuity_discontinuity`：延续与断裂的判断
- `causal_explanation`：因果解释及其证据
- `historiographical_debate`：史学争议中的位置
- `alternative_narratives`：替代叙述
- `scope_limitations`：史料限制带来的结论边界

**评价维度。** 史料可靠性、来源批判、历史语境、因果解释的证据支持。

**容易被强加、其实不适用的字段。**
- 随机抽样与对照组：史料是存留的，不是抽取的。用抽样标准衡量史料选择是判据错位。
- 统计推断与效应量：多数历史问题不建立在统计推断上。
- 预设变量表：把史料编码成变量会先于材料决定发现。
- 史料缺口应记 `source_incomplete` 或 `not_reported`，不得写成作者疏漏。

### P7 · 文献综述与知识综合（`p7_literature_review`）

**适用情形。** 以既有一批研究为材料，做汇总、比较、评价或综合。

**先识别综述类型，再决定分析程序。** 类型不同，要求的内容差别很大，把一种类型的部件
强加到另一种上是本 Profile 最容易出的错。候选类型与各自必须先确定的部件：

| 综述类型 | 必须先确定的部件 |
|---|---|
| 叙述性综述（narrative） | 是否声明检索方式（多数不声明，不声明本身不构成缺陷）；论证主线；纳入文献的选取理由 |
| 批判性综述（critical） | 作者的评价立场；概念性论证的组织方式 |
| 系统综述（systematic） | 检索式、数据库与检索日期；纳入与排除标准；筛选流程与计数；偏倚风险评估方法 |
| 范围综述（scoping） | 研究问题的广度；检索与制图流程；不评价单篇质量（属设计选择） |
| 整合性综述（integrative） | 定性与定量材料的混合方式；综合产出的新框架或新概念 |
| 现实主义综述（realist） | 机制—情境—结果（CMO）配置；理论驱动的检索 |
| 伞形综述（umbrella） | 被纳入的既有综述的检索方式；重叠文献的处理；二次综合的层级关系 |
| 元分析（meta-analysis） | 效应量的定义与转换；模型选择（固定或随机）；异质性指标；发表偏倚检验；敏感性分析 |
| 定性证据综合（qualitative evidence synthesis） | 纳入的定性研究；综合程序（主题综合或元民族志等）；对综合结论的置信度评估 |
| 快速综述（rapid） | 为压缩周期所做的删减（数据库数量、语言、时间范围）；删减带来的覆盖缺口 |

**分析字段。**
- `review_type`：综述类型（先于其他字段确定）
- `search_strategy`：检索来源与检索式（若声明）
- `inclusion_exclusion_criteria`：纳排标准
- `screening_process`：筛选流程与执行者（若声明）
- `analysis_unit`：分析单位（研究、发现、效应量、主题）
- `quality_appraisal`：纳入研究的质量评价方式
- `synthesis_method`：综合方法及其与问题的匹配
- `heterogeneity`：异质性或不可比性的处理
- `coverage_of_literature`：文献覆盖的边界
- `gaps`：作者指出的缺口

**评价维度。** 检索透明度、纳入标准、综合方法与问题的匹配；再按综类型追加该类型特有的
判据（元分析加异质性与偏倚处理，现实主义综述加机制解释的一致性，定性证据综合加综合
结论的置信度评估）。

**容易被强加、其实不适用的字段。**
- 叙述性综述被强加系统综述的部件：检索式、流程图与纳排计数、质量评价表。这一类部件
  在叙述性综述里没有对应的做法。
- 范围综述被强加单篇质量评价：不做质量评价是该类型的设计选择。
- 元分析被强加叙事性理论框架的原创性要求。
- 综述被当作原始研究：综述不产生新数据，`sample_data` 字段在大多数综述里记为
  `not_applicable`。
- 所有综述套用同一份报告清单：清单本身有适用条件。**待核**——若引入某份具体清单
  （如 PRISMA 类），其版本与许可须先登记，`docs/licensing-register.md` 目前未登记。

### P8 · 方法、模型与资源（`p8_methods_models_resources`）

**适用情形。** 贡献落在工具层面：新方法、新模型、新数据集、新语料、新软件、新测量工具。

**分析字段。**
- `problem_addressed`：要解决的问题，以及已有做法为何不足
- `design_principles`：设计所依据的原则
- `system_architecture`：方法、系统或模型的结构
- `implementation`：实现细节与可得的产物
- `validation`：验证方式（对照基线、消融、人工评价等）
- `benchmark`：基准、数据与指标
- `reproducibility`：复现所需的材料与其可得性
- `applicability`：适用范围与已测试的边界
- `limitations`：限制

**评价维度。** 方法有效性、验证质量、可复现性、适用边界。

**容易被强加、其实不适用的字段。**
- 独立的理论原创性要求：工具类贡献的价值在可用性与验证，不在提出新理论。
- 对社会或文化现象的解释：多数方法论文不做这类解释。
- 资源类论文（数据集、语料库）被强加"研究发现"：资源本身是贡献，发现可以留空并记
  `not_applicable`。
- 统计检验套在每一次比较上：对照基线的比较方式依任务而定，不是所有任务都有显著性判据。

---

## 5. 两个可组合模块

模块不单独作为主 Profile。它们描述论文某一层推理的形态，与主 Profile 组合使用。

### M1 · 形式研究（`mod_formal`）

适用：数学证明、形式逻辑、形式语义学，以及论文中具有形式推导结构的部分。

字段：`definitions`（定义）、`axioms`（公理或初始假设）、`propositions`（命题）、
`proofs`（证明）、`corollaries`（推论）、`counterexamples`（反例）、
`formal_assumptions`（形式化时引入的假设）。

可组合的 Profile：P3、P4、P8。可组合的字段要求：形式模块的字段补进主 Profile，
不替代其字段。形式推导部分与经验部分要分开记，推导的有效性不由经验结果担保。

### M2 · 思辨与未来研究（`mod_speculative`）

适用：思辨研究、未来研究、反事实研究、设计虚构（design fiction）。

字段：`scenario_assumptions`（情景假设）、`possibility_space`（可能性空间及其边界）、
`normative_vision`（规范性愿景）、`counterfactual_reasoning`（反事实推理）、
`speculative_claims`（思辨性主张）、`conditions_implications`（条件与后果）。

可组合的 Profile：P3、P4、P5。

**该模块有一条硬要求**：思辨性主张的 `epistemic_status` 不得标为 `explicit` 之外的值时
含糊处理——作者明确提出的思辨主张记 `explicit` 并标明其假设性质，系统自行推演的可能性
记 `inferred`。把思辨主张与已证结论混在一张表里，会改变读者对结论强度的判断。

---

## 6. 实施记录（2026-12-09）

**字段集分流已落地**（`profile_fields.py`）：`PROFILE_FIELDS` 是本文第四节各
Profile 字段清单的代码形态，八个 Profile 共 75 个字段，每个都有中文标签。
两个模块的附加字段在 `MODULE_FIELDS`。

**不适用字段现在会被记下来，而不是消失。** 这是本次改动里最有意义的一条：
旧实现下，某个类型用不到的字段**根本不进记录**，于是「这一点对该研究类型不适用」
与「我们没找到」在界面上长得一模一样。现在它们以 `status: not_applicable` 进账本，
读者能看到工具考虑过它并把它放下了。判定由 `inapplicable_for()` 派生：
一个方法论标准（统计显著性、效力分析、随机化与盲法、编码者间一致性、实验设计）
当且仅当该 Profile 用到它时才不标不适用。

**实测修正两处本文原稿没写清的地方**：

1. **`coding_reliability` 对定性研究适用**。初版实现把五个标准一律按「Profile 没列
   就不适用」处理，于是定性研究被标成「编码者间一致性不适用」——而两个编码者独立
   编码、看一致性，正是定性研究的常规做法。已加 `_STANDARDS_IN_USE` 例外表，
   定性与综述两个 Profile 保留该标准。
2. **Profile 键名以代码为准**。本文原稿用 `p1_empirical`，代码用 `empirical`；
   两者不一致会让下游按本文写的键找不到任何字段。
**字段值的措辞**：新字段没有手写的中文引导语，取值前缀回落到该字段的中文标签
（`假设（原文直引）：…`），不会出现英文键名混在中文报告里。

**75 个字段的抽取规则**（`profile_triggers.py`）：与旧字段问同一个问题的复用其规则
（`analysis_method` 复用 `method`），全新的另写。`uncovered()` 返回空集表示没有
「定义了但抽不出来」的字段——一条测试钉住这一点，因为这个缺口是静默的。

**仍未实施**：思辨模块的 `counterfactual_reasoning` 等字段只声明未实现、
`epistemic_status` 在思辨主张上的强制处理（第 5 节 M2 的硬要求）。
**评价维度已实施**（2026-12-09，`profile_evaluation.py`）：每个 Profile 的判据、
不许总分、评价工具的适用条件与 `not_applicable` 记录，见下节。

---

### 6.1 不做跨 Profile 总评分

不同 Profile 的评价维度回答不同问题。把它们加总成一个分数，等于用一个学术传统里的判据
去衡量另一个传统的论文。**本设计不产出跨学科质量排名或总分。** 报告呈现的是逐维度的
判断、依据与不确定处。

### 6.2 评价工具作为插件，须记录适用条件

批量综合阶段现在用 GRADE-CERQual 的四个组件做置信度自评（`analysis.py:1642`）。
该用法保留，但**不得无条件套用到所有研究类型**。

GRADE、CERQual、RoB 2 各自是为特定研究设计开发的。应用于该设计之外的材料时，其结论
没有解释力。任何一次使用都必须同时记录适用条件：

| 工具 | 适用条件（使用时必须记录） |
|---|---|
| RoB 2 | 随机对照试验的偏倚风险评估。非随机设计不适用。 |
| GRADE | 证据体（一组研究）的分级。单篇非干预性研究不适用。 |
| CERQual | 定性证据综合中对综合结论的置信度评估。单篇定性研究不适用。 |

记录内容：所用工具、被评价的对象、该对象为何落在工具的适用范围内、判据版本。
落在适用范围之外时必须记 `not_applicable` 并写明理由，不得省略字段。

**待核**：上表的适用条件依据是这三个工具的通行用途，本项目尚未逐份核对其官方说明书的
当前版本与条款。引用其名称与用途不涉及许可问题，但若要把其判据写进提示词或复制其
分级表，须先按 `docs/licensing-register.md` 的做法逐项登记。

---

## 7. Profile 不做什么

1. **不做跨 Profile 总评分。** 见 §6.1。
2. **不把一篇论文强塞进一个 Profile。** 三轴都判不出来时输出弃权与理由，仍生成报告。
3. **不把 Profile 当作质量等级。** 试验性研究不比理论建构更好或更差，两者适用不同判据。
4. **不把某 Profile 的字段表当成通用清单。** 缺失字段按六值状态记
   （`present` / `not_applicable` / `not_reported` / `not_found` / `source_incomplete` /
   `uncertain`），"不适用"与"作者未报告"不得压成同一个值。
5. **不因缺字段判缺陷。** 只有在该 Profile 下本应存在的字段缺失，才进入评价讨论。
6. **不为每个 Profile 建独立智能体。** 一个编排流程、共享数据模型、按 Profile 路由的
   提示词与评价模块。
7. **不把 Toulmin 或任何单一论证模型作为所有论文的强制底层结构。**

---

## 8. 待核

- **各轴的完整标签集尚未冻结。** 本文只定 Profile 层。Document Genre、Knowledge
  Operation、Evidence Regime 三个轴的值域属 `docs/schemas/document-profile-schema.md`，
  该文件尚未写。
- **Profile 划分未在真实论文上校准。** 八类是否够用、边界是否可判，需要按
  `evaluation-protocol.md` 的语料与人工核验建立，在此之前不声称这套划分"更准"。
- **P7 的综述类型清单**与既有方法学文献的对应关系未逐项核。本清单按分析程序的需要
  撰写，不取自任何一份分类表。
- **`itemType` 与 Document Genre 的映射未核。** Zotero 条目的类型取值与本文的
  Genre 不是同一套词汇，映射规则需单独设计。
- **模块与主 Profile 的组合是否需要约束上限**（例如一篇论文最多两个 Profile 加两个
  模块），需要真实语料检验后再定。

---

相关：`docs/ADR-019.md`、`docs/schemas/profile-routing-spec.md`、
`docs/schemas/argument-graph-schema.md`、`docs/compliance-remediation.md`、
`docs/proposals/AGRA-architecture-upgrade-plan.md`
