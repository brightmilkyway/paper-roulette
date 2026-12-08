# 第三方许可登记（Paper Roulette）

## 一、本文件是什么

本文件登记 Paper Roulette 可能使用或已经使用的第三方来源的许可状态：学术论文与图书、软件仓库、模型权重、数据集、依赖及其附带资源、用户上传的论文。

- 核对日期：2026-12-08。表中所有条目的访问日期均为该日；此前核对过的条目若未在本轮重抓，会在状态列写明。
- 收录规则：每个条目必须附一个本轮实际抓取过的 URL。没有抓到的页面不写结论；只依据元数据 API 作出的判断，在状态列写明依据是元数据而非出版方页面。
- 本文件不构成法律意见。它记录原文所述的条款，标出不确定处，不下「可以商用」这类结论。
- 本文件依据四组区分建立：**公开可访问 ≠ 开放获取 ≠ 在 GitHub 上可见 ≠ 可商业使用**。四者各自成立与否，要分别核。
- 本项目自身代码以 Apache-2.0 发布（见仓库根 `LICENSE` 与 `README.md` 的「许可」节）。Apache-2.0 允许商业使用，因此第三方材料中的非商业条款（NonCommercial）在本项目中是实际冲突，不是理论问题。

## 二、七类不能混同的对象

| # | 对象 | 说明 |
|---|---|---|
| 1 | 学术理论与抽象方法 | 论证理论、论证区域划分的思路、综述类型学的划分思路。思想与方法本身不受版权保护，可以研究并独立实现。 |
| 2 | 论文的具体文字、图表、分类表与表达 | 论文正文、图表、分类表的具体表述、标签定义、提示词原文。这一层受版权与许可约束，与第 1 层分开记。 |
| 3 | 开源代码 | 仓库中的源码。许可写在仓库的 LICENSE 文件里，按版本核。 |
| 4 | 模型权重 | 权重是独立发布的产物，license 字段可能写 `llama3.1` 这类自定义许可，与代码仓库的许可无关。 |
| 5 | 数据集 | 数据集单独发布、单独许可（如 ODC-BY），与生成它的代码无关。 |
| 6 | 第三方依赖及其附带资源 | 依赖包的许可，以及仓库内的字体、图标、示例数据。仓库主许可通常不覆盖这些附带资源。 |
| 7 | 用户上传的论文 | 用户自己放进本地库的文献。本工具不打包、不再分发其内容。 |

## 三、学术论文与图书

| 来源 | 准确题名 | 出版方与年份 | DOI/URL | 许可（原文所述） | 证据 URL | 状态 |
|---|---|---|---|---|---|---|
| Jaakkola (2020) | Designing conceptual articles: four approaches | AMS Review 10:18-26，Springer，2020-03-09 | 10.1007/s13162-020-00161-0 | CC BY 4.0 | https://api.crossref.org/works/10.1007/s13162-020-00161-0 | 已核实 |
| Mertz, Strech & Kahrass (2017) | What methods do reviews of normative ethics literature use for search, selection, analysis, and synthesis? In-depth results from a systematic review of reviews | Systematic Reviews 6:261，BMC，2017-12-19 | 10.1186/s13643-017-0661-x | CC BY（OpenAlex 记 cc-by，gold OA） | https://api.crossref.org/works/10.1186/s13643-017-0661-x | 已核实 |
| Grant & Booth (2009) | A typology of reviews: an analysis of 14 review types and associated methodologies | Health Information & Libraries Journal 26(2):91-108，Wiley，2009-05-27 | 10.1111/j.1471-1842.2009.00848.x | 未标 CC 许可；Crossref 记的是 Wiley 标准条款；OpenAlex oa_status=closed | https://api.crossref.org/works/10.1111/j.1471-1842.2009.00848.x | 已核实（无开放许可）。Wiley 文章页面在 2026-12-08 返回 403/Cloudflare，未重试；此判断依据 Crossref/OpenAlex 元数据，未依据出版方页面 |
| Teufel, Carletta & Moens (1999) | An annotation scheme for discourse-level argumentation in research articles | EACL 1999，pp.110-117，ACL | ACL ID E99-1015 | CC BY-NC-SA 3.0（ACL 2016 年前规则） | https://aclanthology.org/E99-1015/ | 已核实 |
| Teufel & Moens (2000) | What's Yours and What's Mine: Determining Intellectual Attribution in Scientific Text | EMNLP-VLC 2000，pp.9-17，ACL | 10.3115/1117794.1117796，ACL ID W00-1302 | CC BY-NC-SA 3.0 | https://aclanthology.org/W00-1302/ | 已核实 |
| Teufel (1999) 博士论文 | Argumentative Zoning: Information Extraction from Scientific Text | University of Edinburgh，1999 | 无 ACL Anthology 条目 | 无。ACL 相关页面上未标任何许可 | https://aclanthology.org/people/simone-teufel/ | 待核（原件页面未获取；不能套用 ACL 条款） |
| Teufel et al. (2009) | Towards Domain-Independent Argumentative Zoning: Evidence from Chemistry and Computational Linguistics | EMNLP 2009，pp.1493-1502，ACL | 10.3115/1699648.1699696，ACL ID D09-1155 | CC BY-NC-SA 3.0 | https://aclanthology.org/D09-1155/ | 已核实 |
| Toulmin | The Uses of Argument，第 2 版，262 页 | Cambridge University Press（第 1 版 1958；本版 2003-07-07） | 10.1017/CBO9780511840005 | 专有，保留所有权利。Crossref 记的是 cambridge.org/core/terms；页面显示 "Get access"，无开放许可 | 可打开页面：https://www.cambridge.org/core/books/uses-of-argument/26CF801BC12004587B66778297D5567C ；本轮抓取的 Crossref 条目：https://api.crossref.org/works/10.1017/cbo1840005 | 已核实 |
| Binder, Hennig & Verma (2022) | Full-Text Argumentation Mining on Scientific Publications | WIESP 2022，pp.54-66，ACL，2022-11 | 10.18653/v1/2022.wiesp-1.7 | CC BY 4.0（ACL 2016 年起规则） | https://aclanthology.org/2022.wiesp-1.7/ | 已核实。另有 arXiv 预印本 2210.13084。配套代码仓库 DFKI-NLP/sam 无许可证，论文的 CC BY 4.0 不覆盖代码 |

**ACL 的许可规则**（证据：https://aclanthology.org/faq/copyright/ ）：2016 年之前发表的 ACL 材料为 CC BY-NC-SA 3.0；2016 年起为 CC BY 4.0。因此**同一作者的论文在不同年份可能有不同许可，许可必须逐篇核，不能按作者核**。上表中 Teufel 的三篇（1999、2000、2009）与 Binder et al.（2022）正好落在规则两侧。

## 四、软件仓库

| 项目 | 精确仓库（owner/name） | 许可（原文所述） | 证据 URL | 状态 |
|---|---|---|---|---|
| PaperQA2 | Future-House/paper-qa | Apache-2.0，© 2024 FutureHouse | https://raw.githubusercontent.com/Future-House/paper-qa/main/LICENSE | 已核实 |
| OpenScholar 代码 | AkariAsai/OpenScholar | Apache-2.0 | https://raw.githubusercontent.com/AkariAsai/OpenScholar/main/LICENSE | 已核实 |
| OpenScholar 权重 | OpenSciLM/Llama-3.1_OpenScholar-8B | `llama3.1`，即 Llama 3.1 Community License，**不是 Apache-2.0** | https://huggingface.co/api/models/OpenSciLM/Llama-3.1_OpenScholar-8B | 已核实 |
| OpenScholar 重排器 | OpenSciLM/OpenScholar_Reranker | MIT | https://huggingface.co/api/models/OpenSciLM/OpenScholar_Reranker | 已核实 |
| OpenScholar 检索数据存储 | OpenSciLM/OpenScholar-DataStore-V2 | ODC-BY | https://huggingface.co/api/datasets/OpenSciLM/OpenScholar-DataStore-V2 | 已核实 |
| 基座模型 | meta-llama/Llama-3.1-8B | Llama 3.1 Community License。有门禁；月活超过 700M 需另行取得许可；含可接受使用政策；要求展示 "Built with Llama"；微调模型的名称必须以 "Llama" 开头 | https://huggingface.co/api/models/meta-llama/Llama-3.1-8B | 已核实 |
| storm | stanford-oval/storm | MIT，© 2024 Stanford OVAL | https://raw.githubusercontent.com/stanford-oval/storm/main/LICENSE | 已核实 |
| ASReview | asreview/asreview | Apache-2.0，© 2019 The ASReview Authors | https://raw.githubusercontent.com/asreview/asreview/master/LICENSE | 已核实 |
| Argdown | argdown/argdown | MIT，© 2017 Christian Voigt | https://raw.githubusercontent.com/argdown/argdown/master/LICENSE | 已核实 |
| SynthScholar | sensein/synthscholar | Apache-2.0 | https://raw.githubusercontent.com/sensein/synthscholar/main/LICENSE | 已核实。README 说明主要开发已迁至 `sensein/agent_skills/skills/synthscholar`，该目录的许可未核实 |
| DFKI-NLP/SAM | DFKI-NLP/sam | 无。仓库没有任何 LICENSE 文件，GitHub 的 license 字段为 null | https://github.com/DFKI-NLP/sam （另请求 https://raw.githubusercontent.com/DFKI-NLP/SAM/main/LICENSE 返回 404） | 已核实（无许可） |

**关于 PaperQA2 的更正（重要）**：`Future-House/PaperQA2` 这个仓库不存在（404）。PaperQA2 是 paper-qa 第 5 版及以后的名称，PyPI 包名是 `paper-qa`。登记与引用时必须用 `Future-House/paper-qa`。

**关于 DFKI-NLP/SAM**：没有许可证不等于进入公有领域。无许可的代码默认保留所有权利。另：PyPI 上名为 `sam` 的包属于另一主体（Royal HaskoningDHV，MIT），**不得**拿它当作本仓库的许可证据。

## 五、本项目运行时已在用的第三方内容

以下据仓库自身文件核对（核对日期 2026-12-08）。

| 内容 | 位置 | 许可（原文所述） | 证据 | 状态 |
|---|---|---|---|---|
| wordcloud2.js | `paper_roulette/static/vendor/wordcloud2.js` | MIT。文件头写 "Copyright 2011 - 2019 Tim Guan-tin Chien and contributors. Released under the MIT license" | 同目录 `paper_roulette/static/vendor/wordcloud2.LICENSE`：MIT 全文，版权行为 "Copyright (c) 2011- Timothy Guan-tin Chien, https://timdream.org/"；条款要求在所有副本中保留版权声明与许可声明 | 已核实（以仓库内 vendored 的 LICENSE 文件所述为准） |
| fastapi>=0.115 | `requirements.txt` | 本轮未逐个核实 | — | 待核 |
| uvicorn>=0.30 | `requirements.txt` | 本轮未逐个核实 | — | 待核 |
| httpx>=0.27 | `requirements.txt` | 本轮未逐个核实 | — | 待核 |
| pydantic>=2.7 | `requirements.txt` | 本轮未逐个核实 | — | 待核 |
| numpy>=1.26 | `requirements.txt` | 本轮未逐个核实 | — | 待核 |
| PyYAML>=6.0 | `requirements.txt` | 本轮未逐个核实 | — | 待核 |
| scikit-learn>=1.4 | `requirements.txt`（标注为可选；界面会说明地图需要它） | 本轮未逐个核实 | — | 待核 |
| pytest>=8.0 | `requirements-dev.txt`（开发依赖，`-r requirements.txt` 之上） | 本轮未逐个核实 | — | 待核 |
| @playwright/test 1.64.1 | `package.json` 的 devDependencies（仅界面测试用，不进运行时） | 本轮未逐个核实 | — | 待核 |

上述 Python 与 Node 依赖的许可本轮**没有**逐个核实，不在此处填写猜测值。

附带核对结果：`paper_roulette/static/` 下的 HTML 只引用本地 `/static` 路径，CSS 中没有 `@font-face`、`@import` 或对外 `url()` 引用。仓库内未发现外部 CDN 或远程字体。`README.md` 的「许可」节声明代码为 Apache-2.0，并声明本工具不包含论文正文、PDF 或第三方受版权保护的内容。

## 六、与直觉不符之处

- **PaperQA2 的真实仓库名**是 `Future-House/paper-qa`。`Future-House/PaperQA2` 返回 404；PaperQA2 是版本名，`paper-qa` 是包名。
- **OpenScholar 一个项目里有四种许可**：代码 Apache-2.0、权重 `llama3.1`、重排器 MIT、检索数据存储 ODC-BY。其 README 写的 "Apache 2.0" 只覆盖代码。
- **Llama 3.1 不是 OSI 认可的开源许可**。它带门禁、可接受使用政策、展示署名要求、月活门槛与命名要求。
- **DFKI-NLP/SAM 完全没有许可证**。无许可不是公有领域。PyPI 上同名的 `sam` 是另一家的包。
- **早期 ACL 论文带非商业条款**。2016 年前的 ACL 材料是 CC BY-NC-SA 3.0，含 NC 与 SA 两项限制。
- **Grant & Booth (2009) 是闭源获取**。无开放许可，不能因为「页面上能搜到」就当作可复用材料。
- **Toulmin 是专有图书**，且每一版各有自己的版权。第 1 版（1958）与本版（2003）的版权状态要分开看。
- **仓库主许可不覆盖第三方资源与字体**。ACL 明确其政策只覆盖 ACL 自己的材料。本轮没有逐个检查各仓库内的附带资源。
- **synthscholar 的主要开发线已迁出该仓库**，迁到 `sensein/agent_skills/skills/synthscholar`，那里的许可未核实。

## 七、未核实 / 受阻

1. **Teufel (1999) 爱丁堡博士论文的版权状态**：未获取原件页面，ACL 相关页面上也没有许可声明。不能按 ACL 条款推定。
2. **Wiley 文章页面**：2026-12-08 返回 403/Cloudflare，未重试。Grant & Booth (2009) 的判断依据是 Crossref 与 OpenAlex 元数据，不是出版方页面。
3. **GitHub 匿名 REST API 被限流**：本轮改用已认证的 `gh` CLI 与 raw.githubusercontent.com 取证。这影响的是取证途径，不影响上表中已标「已核实」的条目。
4. **`sensein/agent_skills` 下 synthscholar 技能目录的许可**：未核实。
5. **各仓库内的第三方资源、字体与示例数据**：本轮未查。上表登记的是仓库主许可，不覆盖这些附带内容。

## 八、对本项目的执行要求

1. 在真正采用其中任何一项之前，重新核对该仓库的**当前版本**及其依赖的许可。
2. 代码仓库的许可**不会**延伸到模型权重或数据集。三者分别登记、分别核对。
3. 任何未确认的条目，**不得**登记为「允许商用」。
4. 每一条目保留访问日期。许可会变，登记的价值在于知道它是什么时候读到的。
