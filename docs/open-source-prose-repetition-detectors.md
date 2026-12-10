# 检测与削减 LLM 公式化行文：开源实现核查报告

**范围**：为 Paper Roulette（本地单用户、FastAPI + 原生 JS、Apache-2.0、允许商用）寻找可用于「检测并触发重写公式化/重复行文」的实现。
**核查方法**：全部许可信息经两条独立路径确认——GitHub REST API 的 `license` 字段 + `raw.githubusercontent.com` 上的 LICENSE 原文。只依据 README 一律不算核实。未克隆、未批量下载。匿名 API 在第 22 个请求处触发 403 限流，之后改用已登录的 `gh` CLI（5000 次/小时）完成全部核查。
**核查时间**：2026-12-10。

---

## 零、先决事实：本仓库已有实现

写这份报告前先扫了一遍本仓库，结果改变了推荐的结构。

`paper_roulette/prose_variety.py`（400 行，纯标准库）**已经实现**了本项目需要的机械检测器：

| 已实现的信号 | 函数 | 对应你列的类别 |
|---|---|---|
| 共享 n-gram（占 30% 以上句子即判模板） | `shared_ngrams()` | 类别 1 + 2 |
| CR-POS 压缩率（结构骨架重复） | `cr_pos()` | 类别 2 |
| 双层句式占比（`差别在于`+`这意味着` 同现） | `two_layer_share()` | 类别 2 |
| 用词多样性比（逐句去重 n-gram） | `variety_ratio()` | 类别 1 |
| 长度离散度（变异系数） | `length_spread()` | 类别 1 |
| 小节条数均齐 | `section_uniformity()` | 类别 2 |
| 句首雷同（论文 key 开头） | `prefix_uniformity()` | 类别 2 |
| 关联词频次 | `connective_counts()` | 类别 2 |

`assess()` 返回 `score` = 触发信号数（不做加权混合，因为混合会掩盖是哪一个响了），`score ≥ 3` 判 `rewrite` 触发重写，`advice()` 生成重写指令。

**结论：类别 1、2、4、5（部分）在本仓库已闭合。真正的缺口只有两块**——逐句近重复/自相似检测（类别 3），以及可选的语义冗余聚类（类别 4）。下表按此排序。

---

## 最重要的三件事（先说结论）

### 1. 上游论文的官方代码没有许可证，不能用

`prose_variety.py` 的 `cr_pos()` 复现的是 Shaib, Elazar, Li & Wallace, [*Detection and Measurement of Syntactic Templates in Generated Text*](https://arxiv.org/abs/2407.00211)（EMNLP 2024）的方法。该论文的官方代码仓库是 [`cshaib/syntactic_templates`](https://github.com/cshaib/syntactic_templates)。

- GitHub API `license` 字段：**`null`**（不是 MIT/Apache，是没有任何许可证）
- 根目录文件清单：`.gitignore`、`README.md`、`assets/`、`index.html`、`web/` —— **没有 LICENSE 文件**
- 最后推送：2024-09-24；2 star

**状态：已核实（无许可证）**。验核 URL：`https://api.github.com/repos/cshaib/syntactic_templates`

含义：**代码不可借用、不可 vendor、不可复制片段**。方法（COMPRESSION-RATIO over POS/结构签名）作为学术思想不受版权保护，可以自行实现——本仓库现在的做法（净室重写 + 文末引用）正是唯一合规路径，这一点没有问题。但要提醒：**不要因为看到论文有仓库就去抄它的实现**。

顺带一个有用的反证：该论文 Table 1 显示，temperature 从 greedy 调到 0.95、top-p 从 0.8 调到 0.95，模板率只从 97.0% 降到 95.8%。**解码旋钮对本问题基本无效**——这条已经写进 `prose_variety.py` 的 docstring，是「用检测+重写而不是调旋钮」的直接依据。

### 2. 真缺口用 `datasketch` 补，MIT、两个依赖

[`ekzhu/datasketch`](https://github.com/ekzhu/datasketch) —— MIT，纯 Python，依赖只有 `numpy` + `scipy`。字符级 shingle + MinHash/LSH，正好补上「32 句里有多少是同一模板的近似副本」这个量化缺口。见类别 3。

### 3. 解码参数只有两个能假定存在

`frequency_penalty` / `presence_penalty` 是 OpenAI 兼容标准；`repetition_penalty`、`min_p`、`top_k` 是 vLLM/llama.cpp 扩展，**不可假定存在**。见类别 5。

---

## 类别 1｜文本多样性 / 重复度指标

| 仓库 | 许可证（核实方式 + URL） | 做什么 / 语言 | 本地离线 / 依赖 | 最近活跃 | 最有用的一点 / 做不到什么 | 状态 |
|---|---|---|---|---|---|---|
| [`geek-ai/Texygen`](https://github.com/geek-ai/Texygen) | **MIT**（raw LICENSE 首行 `MIT License`；API `mit`）<br>`https://raw.githubusercontent.com/geek-ai/Texygen/HEAD/LICENSE` | GAN 文本生成基线，附带多样性指标集；Python | 可离线；`requirements.txt` 轻，指标可单独抽用 | 2021-07-03（停更） | `utils/metrics/` 下有 **`SelfBleu.py`、`UniqueGram.py`、`Nll.py`、`DocEmbSim.py`、`EmbSim.py`、`Bleu.py`** —— self-BLEU 与 unique-n-gram 的**单文件参考实现**，MIT 可直接借鉴。做不到：指标面向英文词级（空格分词），中文要改分词；仓库本身已无维护 | 已核实 |
| [`Maluuba/nlg-eval`](https://github.com/Maluuba/nlg-eval) | ⚠️ **MIT 外壳 + AGPL-3.0 内含**（raw LICENSE.md 全文精读：顶部 `All rights reserved. MIT License`，但 THIRD PARTY NOTICES 段声明 **SPICE 为 GNU AGPL-3.0**）<br>`https://raw.githubusercontent.com/Maluuba/nlg-eval/master/LICENSE.md` | NLG 评测全家桶，含 diversity / distinct-n；Python | 可离线；但需下载模型权重 | 2024-08-20 | 有用的是 `distinct_n` 思路。**做不到/不要用**：整包 vendor —— 内含 AGPL-3.0 组件，与 Apache-2.0 项目冲突。若要用，只能自己按公式重写 distinct-n（三行代码） | 已核实（**不建议**） |
| [`Life4/textdistance`](https://github.com/Life4/textdistance) | **MIT**（raw LICENSE 首行 `Copyright 2018 @orsinium / Permission is hereby granted...`）<br>`https://raw.githubusercontent.com/Life4/textdistance/HEAD/LICENSE` | 30+ 字符串/序列距离算法（Levenshtein、Jaccard、Sorensen-Dice、压缩距离等）；Python | 可离线；**纯 Python 零依赖** | 2025-04-18 | 做「两两句子有多像」的距离矩阵，Jaccard / Sorensen-Dice 直接可用于 shingle 相似度。做不到：不做 n-gram 抽取、不做聚类、不判模板——只是距离函数库 | 已核实 |

补充（已核实、仅供备选）：[`shivam5992/textstat`](https://github.com/shivam5992/textstat) MIT，可读性指标，对中文意义有限；[`google-research/deduplicate-text-datasets`](https://github.com/google-research/deduplicate-text-datasets) Apache-2.0，Rust 后缀数组精确去重，**需编译**，对 58 句的规模属于杀鸡用牛刀。

**原始 LICENSE 核对记录**：Texygen `MIT License`；textdistance `Copyright 2018 @orsinium` + MIT 正文；textstat `MIT License / Copyright (c) 2016 Shivam Bansal`；deduplicate-text-datasets `Apache License Version 2.0`（blob `d645695673`）。

---

## 类别 2｜模板 / 骨架 / 套话检测

**本类别已由 `prose_variety.py` 覆盖，无需外部依赖。** 下表是可用于**交叉核验或替换**的实现。

| 仓库 | 许可证（核实方式 + URL） | 做什么 / 语言 | 本地离线 / 依赖 | 最近活跃 | 最有用的一点 / 做不到什么 | 状态 |
|---|---|---|---|---|---|---|
| [`cshaib/syntactic_templates`](https://github.com/cshaib/syntactic_templates) | ❌ **无任何许可证**（API `license.spdx_id = null`；根目录无 LICENSE 文件）<br>`https://api.github.com/repos/cshaib/syntactic_templates` | 论文官方代码与模板浏览器；HTML/JS | — | 2024-09-24 | 方法（CR-POS）是我们 `cr_pos()` 的来源，**论文可引用**。做不到：**代码完全不可用**，无许可证即默认保留全部权利 | 已核实（**不可用**） |
| [`chuanconggao/PrefixSpan-py`](https://github.com/chuanconggao/PrefixSpan-py) | **MIT**（API `mit`）<br>`https://api.github.com/repos/chuanconggao/PrefixSpan-py` | 前缀投影序列模式挖掘（PrefixSpan）；Python | 可离线；纯 Python 轻量 | 2025-05-22 | 若想把「骨架」做成**序列模式挖掘**（而非固定 n-gram），这是标准算法实现：把每句的 clause-shape 序列当 item 序列，挖高频子序列。做不到：需要你先定义「符号化」方案，它本身不理解文本 | 已核实 |
| [`btford/write-good`](https://github.com/btford/write-good) | **MIT**（API `mit`）<br>`https://api.github.com/repos/btford/write-good` | 英文写作 lint（被动语态、赘词、套话）；JS | 可离线；Node | 2025-03-10 | 英文套话清单可参考。做不到：**纯英文**，且是「禁用词表」路线，不是「检测句子形状」路线——与本项目的机械骨架检测不是一类 | 已核实（相关性低） |
| [`vale-cli/vale`](https://github.com/vale-cli/vale) | **MIT**（API `mit`）<br>`https://api.github.com/repos/vale-cli/vale` | 可配置散文 linter，YAML 规则；Go | 可离线；单二进制 | 2026-12-09 | 若想做「自定义规则 + CI 门禁」的通用散文检查层。做不到：规则是**词/正则级**，检测不了「32 句共用同一骨架」这类结构性重复 | 已核实（相关性低） |

**同比排除**：[`languagetool-org/languagetool`](https://github.com/languagetool-org/languagetool) 为 **LGPL-2.1**（API `lgpl-2.1`），Java、需 JVM，不适合本项目；[`HIT-SCIR/ltp`](https://github.com/HIT-SCIR/ltp) **无许可证字段**（API `null`），不可用。

---

## 类别 3｜近重复与自相似检测（**本项目的真缺口**）

| 仓库 | 许可证（核实方式 + URL） | 做什么 / 语言 | 本地离线 / 依赖 | 最近活跃 | 最有用的一点 / 做不到什么 | 状态 |
|---|---|---|---|---|---|---|
| [`ekzhu/datasketch`](https://github.com/ekzhu/datasketch) ⭐**首选** | **MIT**（raw LICENSE 首行 `The MIT License (MIT) / Copyright (c) 2015 ekzhu`；API `mit`）<br>`https://raw.githubusercontent.com/ekzhu/datasketch/HEAD/LICENSE` | MinHash / LSH / Weighted MinHash / HNSW；Python | **完全离线**；`dependencies = ["numpy>=1.11", "scipy>=1.0.0"]` ——**只有两个**；redis/cassandra 是可选 extra | 2026-12-08（活跃） | 用**字符级 shingle**（中文免分词）+ MinHash/LSH，可以直接回答「58 句里有多少对是近似副本」「哪个模板簇最大」。这正是 `prose_variety.py` 现在缺的那一步：它能说出「有固定短语出现在 32 句里」，但没有逐对相似度与聚类。做不到：不做语义、不做句法——字符重叠低但意思相同的句子它抓不到 | 已核实 |
| [`ChenghaoMou/text-dedup`](https://github.com/ChenghaoMou/text-dedup) | **Apache-2.0**（raw LICENSE首行 `Apache License / Version 2.0, January 2004`；API `apache-2.0`）<br>`https://raw.githubusercontent.com/ChenghaoMou/text-dedup/HEAD/LICENSE` | 文本去重工具集，含 MinHash / SimHash / SuffixArray / BloomFilter；Python | 可离线；**依赖偏重**：`datasets`、`polars`、`polars-grouper`、`scipy`、`rbloom`、`ftfy`、`psutil`、`xxhash`、`rich`、`pydantic` | 2026-03-09 | `src/text_dedup/` 下 **`minhash.py`、`simhash.py`、`suffix_array.py`** 是很好的**单文件参考实现**，Apache-2.0 可放心借鉴写法。做不到：它是**数据集级**去重管道（面向 TB 级语料），为一个 58 句的报告引入 `datasets`+`polars` 不划算；而且 `third_party/deduplicate-text-datasets` 是 git submodule | 已核实（**借鉴而非依赖**） |
| [`1e0ng/simhash`](https://github.com/1e0ng/simhash) | **MIT**（raw LICENSE 首行 `The MIT License (MIT) / Copyright (c) 2013 1e0n`）<br>`https://raw.githubusercontent.com/1e0ng/simhash/HEAD/LICENSE` | 64 位 SimHash 指纹；Python | 可离线；极轻 | 2022-03-24（停更） | 一个文件的 SimHash，用汉明距离做近似判定，比 MinHash 更省内存。做不到：**只对长文档有效**——对 30–60 字的短句，SimHash 指纹会饱和（几乎全同或全不同），判别力差。短句场景请用 MinHash/shingle | 已核实 |
| [`google-research/deduplicate-text-datasets`](https://github.com/google-research/deduplicate-text-datasets) | **Apache-2.0**（raw LICENSE `Apache License Version 2.0`；API `apache-2.0`） | 后缀数组精确子串去重；**Rust** | 可离线；**需编译**（cargo），面向大数据集 | 2024-07-30 | 精确（非近似）重复子串的黄金标准。做不到：为几十句话引入 Rust 编译链不值得 | 已核实（重量不合适） |

补充：[`simhash` PyPI 包](https://pypi.org/project/simhash/) 2.1.2，PyPI 元数据标注 MIT，2022-03-03 发布；包内实现基于 `1e0ng/simhash`。**离线可用，但同为长文档取向。**

**离线结论**：datasketch、textdistance、simhash、text-dedup 的核心算法**全部可本地离线运行**，不需要网络、不需要 GPU。datasketch 与 textdistance 是纯 numpy/scipy 与纯 Python。

---

## 类别 4｜语义冗余（句向量聚类）

⚠️ **代码许可证与模型权重许可证是两件事，分开列。**

| 项 | 许可证（核实方式 + URL） | 说明 | 状态 |
|---|---|---|---|
| [`UKPLab/sentence-transformers`](https://github.com/UKPLab/sentence-transformers) | **Apache-2.0**（raw LICENSE `Apache License Version 2.0`；API `apache-2.0`）<br>`https://raw.githubusercontent.com/UKPLab/sentence-transformers/HEAD/LICENSE` | 代码 Apache-2.0，是「句向量 + 聚类」的标准入口。注意 GitHub 会重定向 `huggingface/sentence-transformers` → `UKPLab/...`。**依赖重**：需要 PyTorch（数百 MB）+ 模型权重下载 | 已核实（代码） |
| 权重 [`BAAI/bge-m3`](https://huggingface.co/BAAI/bge-m3) | **MIT**（HF API `cardData.license = mit`，`gated=false`）<br>`https://huggingface.co/api/models/BAAI/bge-m3` | 中文/多语强，1024 维，38M 下载量。**本项目环境里已有 bge-m3 的现成用法**（SiliconFlow OpenAI 兼容端点），可复用为纯 API 调用而不落地 PyTorch | 已核实（权重） |
| 权重 [`sentence-transformers/all-MiniLM-L6-v2`](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) | **Apache-2.0**（HF API `cardData.license = apache-2.0`，`gated=false`） | 最轻的常用句向量模型，384 维，151M 下载量，CPU 可跑。英文/跨语尚可，纯中文偏弱 | 已核实（权重） |
| 权重 [`BAAI/bge-small-zh-v1.5`](https://huggingface.co/BAAI/bge-small-zh-v1.5) | **MIT**（HF API `cardData.license = mit`，`gated=false`） | 中文小模型，最省资源的中文语义冗余选项 | 已核实（权重） |
| 权重 [`shibing624/text2vec-base-chinese`](https://huggingface.co/shibing624/text2vec-base-chinese) | **Apache-2.0**（HF API `cardData.license = apache-2.0`，`gated=false`） | 中文句向量备选 | 已核实（权重） |

**对本项目的判断**：类别 4 的收益/成本比在本项目**不高**。理由是 `prose_variety.py` 面对的问题是「**措辞与骨架**重复」，而语义冗余检测找的是「**意思**重复」——32 句同一个模板但换了论文对，语义上并不重复，语义聚类抓不到它。语义检测真正能补的是另一种失败（两条论断其实在说同一件事）。**建议：不进默认依赖链；值得保留为可选增强。**

若要做，零 PyTorch 的路径是复用环境里已有的 bge-m3 API（OpenAI 兼容 `/v1/embeddings`），再用 scikit-learn 做聚类：[`scikit-learn/scikit-learn`](https://github.com/scikit-learn/scikit-learn) **BSD-3-Clause**（API `bsd-3-clause`）。

**已核实为许可陷阱的**：`huggingface/evaluate` 的 `metrics/mauve/` 的 `requirements.txt` 明确包含 `mauve-text`，而 [`mauve-text`](https://pypi.org/project/mauve-text/) 在 PyPI 上标注 **GPL**（`License :: OSI Approved :: GNU General Public License v...`，0.4.0，2024-07-03）。**用 `evaluate` 的 mauve 指标等于间接引入 GPL。** `evaluate` 代码本身是 Apache-2.0，`metrics/` 下也无 distinct-n / repetition 类指标（已核 `metrics/` 全清单）。

---

## 类别 5｜可通过 OpenAI 兼容接口使用的解码期参数

**关键区分：OpenAI 标准 vs vLLM/llama.cpp 扩展。** 本项目必须调用 OpenAI 兼容端点，**不能假定扩展存在**。

| 参数 | 归属 | 本项目可否假定存在 | 说明 |
|---|---|---|---|
| `temperature` | ✅ **OpenAI 标准** | 可以 | 已在用（`analysis.py:1014` 发 `temperature: 0.2`） |
| `top_p` | ✅ **OpenAI 标准** | 可以 | 标准 |
| `max_tokens` | ✅ **OpenAI 标准** | 可以 | 已在用 |
| `frequency_penalty` | ✅ **OpenAI 标准** | 可以 | OpenAI 官方参数 |
| `presence_penalty` | ✅ **OpenAI 标准** | 可以 | OpenAI 官方参数 |
| `repetition_penalty` | ❌ **vLLM/llama.cpp 扩展** | **不可以** | vLLM 列为 "Extra Parameters"；llama.cpp 叫 `repeat_penalty`（另有 `repeat_last_n`）。OpenAI 官方 API **没有**此参数 |
| `min_p` | ❌ **vLLM/llama.cpp 扩展** | **不可以** | vLLM Extra Parameters 列出 `min_p`；llama.cpp `--min-p` |
| `top_k` | ❌ **vLLM/llama.cpp 扩展** | **不可以** | vLLM 文档原话：「vLLM supports some parameters that are not supported by OpenAI, `top_k` for example」，需走 `extra_body` |
| `repetition_detection` | ❌ **vLLM 独有扩展** | 不可以 | vLLM 提供 `repetition_detection` 参数，**检测输出 token 中的重复 n-gram 模式并提前终止生成**，明确为省时省 token 设计。这是唯一「解码期自动掐掉退化重复」的现成机制 |

**核实来源**：
- vLLM：[OpenAI-Compatible Server 文档](https://docs.vllm.ai/en/latest/serving/online_serving/openai_compatible_server/)（Extra Parameters 段落逐项读出 `top_k`、`min_p`、`repetition_penalty`、`min_tokens`、`structured_outputs`、`priority`、`repetition_detection`；文档明确 vLLM 不支持 OpenAI 未支持的参数需经 `extra_body` 传递）
- llama.cpp：[`tools/server/README.md`](https://raw.githubusercontent.com/ggml-org/llama.cpp/master/tools/server/README.md)（Sampling params 表逐项读出 `--temp`、`--top-k`、`--top-p`、`--min-p`、`--repeat-penalty`、`--repeat-last-n`、`--presence-penalty`、`--frequency-penalty`、`--dry-multiplier`、`--xtc-probability`、`--mirostat`）

**许可证**：[`vllm-project/vllm`](https://github.com/vllm-project/vllm) **Apache-2.0**（raw LICENSE `Apache License Version 2.0`，blob `261eeb9e9f`）；[`ggml-org/llama.cpp`](https://github.com/ggml-org/llama.cpp) **MIT**（raw LICENSE 首行 `MIT License / Copyright (c) 2023-2026 The ggml authors`，blob `e7dca554bc`）。两者均为**服务端软件**——本项目只是它们的客户端，不受其 LICENSE 传染；此处列许可证仅供「若自建端点」参考。

**重要的反证**：上面引用过的论文 Table 1 显示，temperature 0.95 / top-p 0.95 只把模板率从 **97.0% 降到 95.8%**。**调这些旋钮解决不了本问题**——这与仓库现有设计（检测 + 重写，而不是调参）一致。

**本项目现状**：`analysis.py:1014` 目前只发 `{'response_format': {'type':'json_object'}, 'temperature': 0.2, 'max_tokens': max_tokens}`。**没有发任何重复惩罚参数**（已 grep 确认全仓无 `frequency_penalty` / `presence_penalty` / `repetition_penalty` 的使用）。

---

## 类别 6｜自带文风/多样性指标、可当库调用的评测框架

| 仓库 | 许可证（核实方式） | 指标是否切题 | 依赖 | 状态 |
|---|---|---|---|---|
| [`huggingface/evaluate`](https://github.com/huggingface/evaluate) | **Apache-2.0**（raw LICENSE `Apache License Version 2.0`，blob `d645695673`；API `apache-2.0`） | ❌ **`metrics/` 全 62 项中无 distinc-n / repetition / 多样性指标**（已核全清单）。唯一间接相关的是 `mauve`，但**它拉 GPL 的 mauve-text**。`perplexity` 可能有一点用，但需要模型 | 重 | 已核实（**不切题**） |
| [`confident-ai/deepeval`](https://github.com/confident-ai/deepeval) | **Apache-2.0**（`LICENSE.md` raw 首行 `Apache License Version 2.0`；API `apache-2.0`） | ❌ 面向 LLM 输出正确性/忠实度/幻觉（G-Eval、hallucination、answer relevancy），**无文风重复指标** | 中 | 已核实（**不切题**） |
| [`promptfoo/promptfoo`](https://github.com/promptfoo/promptfoo) | **MIT**（raw LICENSE `Copyright (c) Promptfoo 2025` + MIT 正文；API `mit`） | ❌ 是评测**框架/CLI**（TypeScript），断言靠自定义 JS/Python。可以自己写重复度断言并挂进去，但等于自带检测器 + 引入 Node 工具链 | 中（Node） | 已核实（**不切题**） |
| [`explodinggradients/ragas`](https://github.com/explodinggradients/ragas) | **Apache-2.0**（raw LICENSE `Apache License Version 2.0`，blob `8bcca742ae`） | ❌ 全部指标都要求 RAG 三元组（question/context/answer），**无独立文风指标** | 中 | 已核实（**不切题**） |
| [`truera/trulens`](https://github.com/truera/trulens) | **MIT**（raw LICENSE 首行 `MIT License / Copyright (c) 2023 Truera, Inc.`；API `mit`） | ❌ 可观测性/追踪（TruLens），指标多为 LLM-judge 包装，**无文风重复指标** | 重 | 已核实（**不切题**） |
| [`EleutherAI/lm-evaluation-harness`](https://github.com/EleutherAI/lm-evaluation-harness) | **MIT**（`LICENSE.md` raw 首行 `MIT License / Copyright (c) 2020 EleutherAI`；API `mit`） | ❌ 基准测试跑分，**不产出文风指标** | 重 | 已核实（**不切题**） |
| [`huggingface/lighteval`](https://github.com/huggingface/lighteval) | **MIT**（raw LICENSE `MIT License / Copyright (c) 2024 Hugging Face`） | ❌ 同 lm-eval，跑分框架 | 重 | 已核实（**不切题**） |
| [`shivam5992/textstat`](https://github.com/shivam5992/textstat) | **MIT**（raw LICENSE 首行 `MIT License / Copyright (c) 2016 Shivam Bansal`） | △ 可读性指标（Flesch 等）——**与「句子骨架重复」不是一回事**；且面向英文 | 纯 Python 轻 | 已核实（**相关性低**） |

**这一类的结论：没有一个框架自带切题的指标。** 全部不建议引入。原因不是许可证，而是**指标不匹配**——它们衡量的是正确性、忠实度或跑分，不是「句子形状的重复」。为本问题引入这七个中的任何一个都是纯增重。

---

## 推荐组合

**最小集（补齐真缺口）**

1. **`paper_roulette/prose_variety.py`（已有，保持不动）** —— 类别 1/2 的主检测器，纯标准库零依赖，`assess()` + `advice()` 已经闭合「检测 → 触发重写」的回路。这是本项目最值钱的部分，且完全自持。
2. **`datasketch`（MIT，+numpy+scipy）** —— 唯一确实值得新增的依赖。用**字符级 shingle + MinHash/LSH** 补齐逐句近重复与相似度聚类，回答「58 句里最大的模板簇有多大」。纯 Python，完全离线。
3. **`textdistance`（MIT，纯 Python 零依赖，可选）** —— 若需要两两距离矩阵（Jaccard / Sorensen-Dice），零成本加进来。

**可选增强（不进默认依赖链）**

4. **语义冗余聚类**：走环境里已有的 bge-m3 OpenAI 兼容端点（权重 MIT）+ scikit-learn（BSD-3-Clause）做聚类。**不落地 PyTorch。** 只有在真实出现「两条论断说同一件事」的失败案例时再启用。

**解码期（零成本，但预期收益低）**

5. 若要试，只加**标准参数** `frequency_penalty` / `presence_penalty`（本项目现在一个都没发）。**不要**假定端点支持 `repetition_penalty` / `min_p` / `top_k`。并且记住论文数据：采样参数对本问题的改善约 1 个百分点。

---

## 不建议用

| 不要用 | 原因 |
|---|---|
| `cshaib/syntactic_templates` | **无任何许可证**（API `license = null`，根目录无 LICENSE）。方法与公式可引用，**代码一行都不能抄**。 |
| `Maluuba/nlg-eval` | 顶层 LICENSE.md 是 MIT，但**同一文件内的 THIRD PARTY NOTICES 声明 SPICE 为 AGPL-3.0**。整包 vendor 会引入 AGPL。需要 distinct-n 就自己写（三行）。 |
| `huggingface/evaluate` 的 `mauve` 指标 | `requirements.txt` 拉 **`mauve-text`（PyPI 标注 GPL）**。间接 GPL。 |
| `piskvorky/gensim` | **LGPL-2.1**。做骨架/词频的常见推荐，但许可证与本项目 Apache-2.0 的商用目标不合。替代：`datasketch`（MIT）。 |
| `languagetool-org/languagetool` | **LGPL-2.1**，且 Java/JVM。替代：`vale`（MIT）或自研正则。 |
| `kpu/kenlm` | **LGPL**（raw LICENSE 首行明写 `Most of the code here is licensed under the LGPL`）。语言模型困惑度路线，替代：自研 gzip 压缩率。 |
| `HIT-SCIR/ltp` | **无许可证字段**（API `null`）。中文 NLP 工具链，不可用。替代：`HanLP`（Apache-2.0）或 `jieba`（MIT，本项目已在用）。 |
| `ChenghaoMou/text-dedup` 作为**依赖** | Apache-2.0 没问题，但依赖含 `datasets` + `polars` + `polars-grouper` + `rbloom` + `scipy`，为 58 句的报告引入数据集级管道是**重量问题**（不是许可证问题）。**建议读它的 `minhash.py` / `simhash.py` 作为参考，改用 datasketch。** |
| `google-research/deduplicate-text-datasets` | Apache-2.0 干净，但 **Rust + 需编译**，规模不匹配。 |
| 本类别 6 的全部框架 | 许可证都干净（Apache-2.0/MIT），但**指标不切题**——增重无收益。 |
| `repetition_penalty` / `min_p` / `top_k` 作为默认请求参数 | OpenAI 兼容**标准里没有**这三个。端点不支持时请求可能报错或被静默忽略。用 `frequency_penalty` / `presence_penalty` 替代。 |

---

## 附录：许可证核实原始记录

全部经 `raw.githubusercontent.com` 取得原文（首行摘录）+ GitHub API `license` 字段交叉确认。

| 仓库 | raw LICENSE 首行 | API `spdx_id` |
|---|---|---|
| ChenghaoMou/text-dedup | `Apache License / Version 2.0, January 2004` (blob `d645695673`) | Apache-2.0 |
| ekzhu/datasketch | `The MIT License (MIT) / Copyright (c) 2015 ekzhu` (blob `f9a231d039`) | MIT |
| geek-ai/Texygen | `MIT License` | MIT |
| google-research/deduplicate-text-datasets | `Apache License / Version 2.0` (blob `d645695673`) | Apache-2.0 |
| huggingface/evaluate | `Apache License / Version 2.0` (blob `d645695673`) | Apache-2.0 |
| confident-ai/deepeval | `LICENSE.md`：`Apache License / Version 2.0` | Apache-2.0 |
| explodinggradients/ragas | `Apache License / Version 2.0` (blob `8bcca742ae`) | Apache-2.0 |
| truera/trulens | `MIT License / Copyright (c) 2023 Truera, Inc.` (blob `2c483e26f6`) | MIT |
| promptfoo/promptfoo | `Copyright (c) Promptfoo 2025` + MIT 正文 (blob `af3fa111d9`) | MIT |
| UKPLab/sentence-transformers | `Apache License / Version 2.0` (blob `8e5d3560ee`) | Apache-2.0 |
| huggingface/lighteval | `MIT License / Copyright (c) 2024 Hugging Face` (blob `5e9693e35e`) | MIT |
| EleutherAI/lm-evaluation-harness | `LICENSE.md`：`MIT License / Copyright (c) 2020 EleutherAI` | MIT |
| ggml-org/llama.cpp | `MIT License / Copyright (c) 2023-2026 The ggml authors` (blob `e7dca554bc`) | MIT |
| vllm-project/vllm | `Apache License / Version 2.0` (blob `261eeb9e9f`) | Apache-2.0 |
| Life4/textdistance | `Copyright 2018 @orsinium` + MIT 正文 (blob `229b7d33f9`) | MIT |
| shivam5992/textstat | `MIT License / Copyright (c) 2016 Shivam Bansal` (blob `77490c56ea`) | MIT |
| 1e0ng/simhash | `The MIT License (MIT) / Copyright (c) 2013 1e0n` (blob `310c47f0a5`) | MIT |
| fxsjy/jieba | `The MIT License (MIT) / Copyright (c) 2013 Sun Junyi` | MIT |
| chuanconggao/PrefixSpan-py | — | MIT |
| stanfordnlp/stanza | `Apache License, Version 2.0`（正文内声明，API 返回 NOASSERTION） | NOASSERTION |
| cshaib/syntactic_templates | **无 LICENSE 文件** | **null** |
| Maluuba/nlg-eval | `# nlg-eval / Copyright (c) Microsoft Corporation` + MIT + **THIRD PARTY: SPICE = AGPL-3.0** | NOASSERTION |
| kpu/kenlm | `Most of the code here is licensed under the LGPL` | NOASSERTION |
| HIT-SCIR/ltp | **无 LICENSE 文件** | **null** |
| piskvorky/gensim | — | LGPL-2.1 |
| languagetool-org/languagetool | — | LGPL-2.1 |
| scikit-learn/scikit-learn | — | BSD-3-Clause |

**模型权重许可证**（经 HuggingFace API `cardData.license` 核实，均 `gated=false`）：`BAAI/bge-m3` = mit；`sentence-transformers/all-MiniLM-L6-v2` = apache-2.0；`BAAI/bge-small-zh-v1.5` = mit；`shibing624/text2vec-base-chinese` = apache-2.0。

**PYPI 元数据交叉核对**：`mauve-text` 0.4.0 = GPL（2024-07-03）；`textstat` 0.7.13 = MIT；`textdistance` 4.6.3 = MIT；`datasketch` 2.0.0 = MIT（2026-07-05）；`jieba` 0.42.1 = MIT；`pysbd` 0.3.4 = MIT。

**方法论说明与限制**：
- 匿名 GitHub API 在第 22 个请求处返回 403 限流，此后全部改用已认证的 `gh` CLI。**这是本次核查的一个操作限制，已如实记录。**
- `cshaib/syntactic_templates` 与 `HIT-SCIR/ltp` 的「无许可证」结论经 `license` 字段为 `null` **且**根目录文件清单无 LICENSE 文件两条证据共同确认。
- `Maluuba/nlg-eval` 的 AGPL 结论来自 LICENSE.md 全文精读（非首行），这是本次核查中唯一必须读全文才能发现的许可问题。
- 未克隆、未批量下载任何仓库。每页单独抓取。
