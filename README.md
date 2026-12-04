# Paper Roulette · 学术偶遇与探索

一个跑在本机的个人工具。它不管理文献，只做一件事：让你在已有的 Zotero 文献库里遇见不期而至的论文，并且能顺着一条线索把几篇论文放在一起读。

- 文献、分类、PDF 全文的唯一事实来源仍然是 Zotero。
- 语义检索复用你已有的向量索引，不新建索引、不改配置。
- 本工具只保存探索记录、阅读状态、笔记、阅读专题和分析结果。

![发现页](docs/screenshots/demo-discovery.png)

## 为什么做这个

文献检索工具的目标是"更快找到你要的那篇"。这个工具的目标不同：**让你遇见你没想到要找的那篇**。

所以它有几处刻意的设计：

- **随机性和推荐是分开的**。抽卡是真的随机（全库等概率），不是"AI 觉得你会喜欢"。跨界抽取才用语义距离，但距离只是筛选条件，不是推荐理由。
- **不要求读完**。一次偶遇可以只留下一条笔记、一个问题。轻量探索是被鼓励的。
- **结论必须能回指原文**。AI 报告里的每条引文都要能在所读的页面或摘要里逐字找到；找不到的会被移除，缺证据的"原文陈述"会被降级为"待核"。

## 功能

| 页面 | 做什么 |
|---|---|
| 发现 Discovery | 抽卡入口、五种抽取模式、语义索引状态与一键更新、最近偶遇 |
| 论文探索 Paper Explorer | 单篇题录与 Zotero 原文入口、AI 深度挖掘、语义关联、笔记与收藏 |
| 批量速刷 Batch Review | 订阅期刊速刷、在库文献速刷、自定义速刷；多选批量操作；深度比较报告 |
| 库总览 Library Map | 全库文献的向量空间散点图 + 完整文献列表，可搜索、筛选、定位 |
| 我的发现 My Discoveries | 偶遇记录、收藏与阅读状态、阅读专题、报告、笔记、任务记录 |
| 期刊动态 Journal Watch | 订阅公共 RSS 或 ISSN，查看新论文目录，翻译、多选、批量存入 Zotero |

### 五种抽取模式

- **全库随机**：在完整顶层文献候选集中等概率抽取。
- **分类抽取**：限定某个 Zotero 合集（含其子合集）。
- **遗忘抽取**：优先本工具中尚未访问过的文献，其次抽取最早访问的一组。
- **跨界抽取**：先用现有索引算出真实余弦距离，再在设定距离区间内随机抽取。
- **关联抽取**：以指定论文为种子，从其语义邻居中随机抽取。

距离区间可调，界面同时显示本次索引覆盖率。距离是向量空间里的一个数，不是"跨学科程度"的保证。

### 深度比较报告

报告的比较维度**由模型读完这批文献的研究设计后当场提出**，不是固定模板。代码层会拒绝"整体概览/横向比较/分歧/互补"这类空壳标题，也会拒绝自评过于泛化的维度（如"年份"）。

流程：本地抽取研究设计画像（零成本）→ 提出比较维度 → 逐维对照 → 裁决冲突 → 综合论证与缺口 → 本地校验拼装。

几条硬约束落在代码里，不靠提示词：

- 对照论断**必须点名至少两篇文献**，只讲一篇的会被丢弃——从机制上消灭"每篇说一遍"。
- 真实分歧的判定三条件缺一不可（同一研究问题 + 同一被测量构念 + 结论方向相反）；对象/尺度/概念不同的一律归入"不可比"，不与分歧混在一起。
- 每条对照带置信度与降级理由（GRADE-CERQual 口径）。
- 报告含一个比较矩阵（行=文献，列=维度），**读列不读行**；某篇在某维没有证据时显式留空，不用常识补。

![批量速刷](docs/screenshots/demo-batch.png)

### 写入 Zotero 时留痕

从期刊目录存入 Zotero 不是裸写入。工具会同时写四处：

| 位置 | 内容 |
|---|---|
| 条目 `extra` | `Journal Watch: <期刊名> (<ISSN 或 feed>)`，可在 Zotero 里搜索 |
| 条目标签 | `Paper Roulette`（并集，不覆盖你已有的标签） |
| 合集归属 | 你指定的合集；留空则按期刊名建 `期刊动态 · <期刊名>` |
| 子笔记 | 标题「为什么留下它」，正文含期刊、日期、DOI、译名、你的备注 |

存入前按 DOI 精确查已有条目：库里已有就只补写缺失的标签和笔记，不重复建条目，也不覆盖你已有的 `extra`（很多 Zotero 库用它放 Citation Key）。

### 沉淀到别处

报告和笔记都能一次导出两种格式：

- **Markdown**（带 YAML front matter：标题、时间、文献 key、材料范围、模型）——纯文本工作流可直接使用。
- **HTML**（OneNote 粘贴友好）——新开一页排好版的网页，点复制再粘进 OneNote，标题层级与引用都保留。

导出格式与 OneNote/Obsidian 的取舍见 [docs/onenote-to-obsidian.md](docs/onenote-to-obsidian.md)。

## 安装

需要 Python 3.11+。

```bash
git clone https://github.com/brightmilkyway/paper-roulette.git
cd paper-roulette
python -m venv .venv
# Windows: .venv\Scripts\activate   macOS/Linux: source .venv/bin/activate
pip install -e ".[test]"
```

### 只想先看看界面

不用装 Zotero，用内置的演示模式（全部是虚构数据，不碰你的任何文献）：

```bash
# Linux / macOS
PAPER_ROULETTE_DEMO=1 python -m uvicorn paper_roulette.app:app --port 3291

# Windows PowerShell
$env:PAPER_ROULETTE_DEMO=1; python -m uvicorn paper_roulette.app:app --port 3291
```

打开 <http://127.0.0.1:3291>。

![库总览](docs/screenshots/demo-library-map.png)

### 接入你自己的 Zotero

1. 安装 [`zotero-cli`](https://pypi.org/project/zotero-mcp-server/)（它负责读题录、合集与 PDF 全文）。
2. 配置 AI 服务（见下）。
3. 启动：

```bash
python -m uvicorn paper_roulette.app:app --port 3291
```

只监听 127.0.0.1。论文探索页会给出 `zotero://` 链接，直接跳回 Zotero 打开原文。

Windows 用户也可以直接双击 `启动 Paper Roulette.cmd`。

## 配置

### AI 服务

需要一个 OpenAI 兼容的接口。最简单的做法是设三个环境变量：

```bash
export PAPER_ROULETTE_AI_BASE_URL=https://api.deepseek.com/v1
export PAPER_ROULETTE_AI_MODEL=deepseek-flash
export PAPER_ROULETTE_AI_API_KEY=sk-...
```

也可以用 `PAPER_ROULETTE_AI_CONFIG` 指向一个 provider 配置文件（YAML），里面写 `baseURL`、`model` 和 `apiKeyEnv`。若你用的是 [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness)，本工具会自动读取它的 provider 配置，无需额外设置。

密钥只在服务端读取，不写日志、不回传前端、不进版本库。

### 其它

| 变量 | 作用 |
|---|---|
| `PAPER_ROULETTE_DATA_DIR` | 探索数据库位置，默认 `runtime-data/` |
| `PAPER_ROULETTE_DEMO` | 设为 `1` 启用演示模式 |
| `PAPER_ROULETTE_ZOTERO_CLI` | `zotero-cli` 可执行文件路径 |
| `PAPER_ROULETTE_TOOL_PYTHON` | 跑语义 worker 的 Python（需含 `chromadb`、`numpy`） |
| `PAPER_ROULETTE_CHROMA_PATH` | 语义索引路径（一般由 zotero-cli 的配置提供） |
| `PAPER_ROULETTE_AI_PROXY` | 仅当必须走代理时显式指定；默认直连 |

### 语义索引

向量空间与语义检索读的是你**已有的**索引（zotero-cli 配套的 Chroma 库），本工具只读不写。发现页有一键更新入口：更新只处理新增与变更的条目；整库重建很慢，会先提示。

## 数据与隐私

- 探索数据库在 `runtime-data/discoveries.sqlite`（含偶遇记录、收藏与已读状态、笔记、阅读专题、报告、任务、期刊缓存）。**不入版本控制**。
- 论文 PDF、题录、分类体系**不复制**，只存 Zotero key 与分析结果。
- 本地 API 绑定 127.0.0.1，变更请求需要本地会话 token，跨站请求被拒。
- 期刊目录只接受公共 HTTP(S) 地址，拒绝指向本机或内网的地址；不自动下载全文。
- AI 请求只在点击"开始深度挖掘"时发出，界面会先显示用到的服务与模型。

## 设计取舍

几处不做什么，都写在 ADR 里：

- [ADR-001](docs/ADR-001.md) —— 复用边界、数据范围、失败处理
- [ADR-002](docs/ADR-002.md) —— 写入 Zotero 时的来源留痕
- [ADR-003](docs/ADR-003.md) —— 为什么比较维度必须从文献里长出来
- [ADR-004](docs/ADR-004.md) —— 库总览的多尺度投影与保真度指标
- [ADR-005](docs/ADR-005.md) —— 证据账本与深度综合
- [ADR-006](docs/ADR-006.md) —— 跨学科迁移工作区（设计已定，尚未实现）

不建第二套文献库、向量库或分类体系；不改 Zotero 的同步工作流；不替你决定合集结构；不声称知道你过去读过什么。

### 库总览：投影是视角，不是地理

同一个向量空间可以有不同的二维呈现，所以库总览页把**投影方法**和**分区方式**分开给你选：

| 投影 | 强项 |
|---|---|
| UMAP（默认） | 局部语义邻域；`n_neighbors` 决定观察尺度（15 局部细 / 30 / 50 全局多） |
| 经典 MDS | 全局结构，坐标轴的"正特征值份额"可读 |
| PCA | 线性基准，方差解释率是标准含义 |

分区可选 K-means（默认，强制划分）、HDBSCAN（允许噪声）、层次聚类。三者不混为一谈：投影负责展示，分区负责组织。

页面顶部给出四个**实测**指标，而不是一句"仅供参考"：

| 指标 | 含义 |
|---|---|
| trustworthiness@10 | 投影是否制造了原空间里并不存在的近邻 |
| 邻域召回 | 原空间的重要近邻有多少在图上仍然靠近 |
| 距离秩相关 | 原空间与图上的距离排序一致程度（Spearman） |
| 稳定性 | 换随机种子后主要距离结构是否保持 |

**图上的相邻不保证原空间里也相邻**——压缩会制造假近邻，反过来图上很远的两篇也可能原本很近。簇的形状与密度不能按面积读。这句话写进了界面，不是免责声明，是可测量的结论：在这份 717 篇的文献库上，UMAP 的 trustworthiness 约 0.86，PCA 约 0.70。

另外，HDBSCAN 在通用嵌入模型产出的文献库上**可能找不到任何密集簇**（本库即是），此时它会如实报告"多数条目为噪声"并说明这意味着语义分布接近均匀，而不是假装分出了主题。

### 证据账本：每个字段都能回指原文

单篇分析与批量综合之间有一层结构化的**研究画像**：研究问题、理论框架、核心构念、分析单位、情境、数据、方法、操作化、主要发现、隐含假设、局限等，字段集随论文类型（理论／实证／方法／综述）变化。

每个字段都带 `key / page / quote / source`：

- 标注为有证据的字段，其引文必须能在所读页面里**逐字找到**，否则降级为待核或留空。
- 页码只能是真实存在的 **PDF 物理页**；来自摘要的证据页码为空。不推算印刷页码。
- 证据不足时字段留空，不用常识补；覆盖不全时在报告里说明依据范围。

批量综合的证据预算**按篇均分**（轮转分配），不是让前几篇吃掉全部额度。比较维度确定后按维度重新取证，而不是每个维度都复用同一批通用材料。

## 测试

```bash
python -m pytest tests -q
```

全部是本地 mock 与合成数据，不产生模型费用。

## 目录

```
paper_roulette/
  app.py             FastAPI 路由、抽卡与批量任务编排
  zotero.py          Zotero CLI 边界（题录、证据、语义评分入口）
  semantic_worker.py 只读现有向量库的评分进程
  map_worker.py      只读向量：从现有索引取出条目级向量与内部跨度
  map_projection.py  投影、分区与保真度指标（在应用进程，需 sklearn）
  map_routes.py      库总览页路由
  ledger.py          证据账本：结构化研究画像与逐字溯源
  analysis.py        AI 分析、证据校验、六阶段综合、翻译、期刊筛选
  deposit.py         写入 Zotero 时的来源留痕
  export.py          Markdown / HTML 导出
  journals.py        期刊 RSS / Crossref 目录
  store.py           探索状态 SQLite
  demo.py            演示模式（虚构数据）
  static/            中文界面
docs/                架构决策与评估文档
tests/               pytest
```

库总览的向量读取与投影计算**跑在两个解释器里**：读 Chroma 的那个不含 scikit-learn，而投影需要它。把 sklearn 装进工具环境会随 `uv tool upgrade` 一起丢失，所以拆成"worker 只读向量、应用进程做投影"。UMAP 依赖 `umap-learn`（可选：缺了会自动退回经典 MDS 并在页面上说明）。

## 许可

[Apache License 2.0](LICENSE)

代码以 Apache-2.0 发布。它是本项目自己的代码；本工具不包含任何论文正文、PDF 或第三方受版权保护的内容——文献内容始终留在你自己的 Zotero 库里。
