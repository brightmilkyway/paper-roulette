# Zotero 与现有语义索引集成

适配入口为 `paper_roulette.zotero.ZoteroGateway`，错误统一抛 `IntegrationError`，支持 `str(error)`、`error.message` 与 `error.code`。默认绑定个人文库 `{"type":"user","id":0}`。所有题录、合集、PDF 文本和 DOI 导入均经 `zotero-cli --json`，不自行调用 Zotero API，不直接访问 Zotero SQLite。

## 接口

| 方法 | 返回与行为 |
| --- | --- |
| `status()` | `available`、`library`、`total_items`、`total_collections`、`complete`、`semantic`、`warnings`；索引不可用时保留题录状态并报告真实错误 |
| `items(refresh=False)` | 完整题录摘要列表；进程内缓存 60 秒，返回深拷贝 |
| `collections(refresh=False)` | 合集列表，保留 `parentCollection`；缓存 60 秒 |
| `paper(key)` | 单篇完整元数据，转为统一 schema |
| `evidence(key, max_pages=40, max_chars=90000)` | PDF 原文分页、覆盖级别、摘要、物理总页数、警告与内容指纹 |
| `semantic(query='', seed_key='', min_distance=0, max_distance=2, limit=100, allowed_keys=None)` | 对当前文库中的全部允许且已索引条目计算距离，再筛范围、排序和限制结果数 |
| `import_doi(doi)` | 显式执行 `add doi <doi> --if-exists skip`；不会更新索引 |

`query` 与 `seed_key` 必须恰好提供一项。`allowed_keys=None` 表示当前完整文库；空列表表示空候选集。距离范围为闭区间，须在 `[0,2]` 内；结果上限为 1–1000。

单篇 schema：

```text
{key,title,authors:[str],abstract,year:int|null,date,journal,volume,issue,
 doi,tags:[str],collections:[str],item_type,zotero_uri,
 date_added?,date_modified?,library:{type,id,...}}
```

summary 的 `creators.type/first/last` 与 metadata 的 `creatorType/firstName/lastName` 均能规范化。作者仅取 author；机构作者保留 name，纯中文姓名合并为姓在前。元数据使用 CLI 原始完整 record，而列表使用 summary，故列表缺失摘要等字段时保留空值。

## 列表完整性与文库身份

CLI `get recent` 没有 offset 参数。本适配层使用 `get recent --limit 1000`；满 1000、截断标记、下一页标记、计数不一致或重复 key 都抛错，不将该列表描述为可均匀全库随机的总体。超过此规模时须先提供经过验证的完整枚举接口，再调整此策略。合集显式使用 `get collections --limit 10000`，达到上限同样拒绝声称完整。

子进程环境固定传入 `ZOTERO_LIBRARY_TYPE` 和 `ZOTERO_LIBRARY_ID`，并校验 metadata 返回的 library。合集、缓存、题录与语义候选共用相同身份；未知文库候选 key 被拒绝。默认个人库链接使用 `zotero://select/library/items/<KEY>`，群组库链接使用 `zotero://select/groups/<ID>/items/<KEY>`。语义索引的 `group_id=0` 表示个人库；其他值对应群组 ID。没有 `group_id` 的旧块无法证明归属，会排除并给警告。

## 原文与页码

`evidence` 先获取完整题录，再按最多 40 页一批调用 `read --start-page/--end-page`，低于 CLI 的单次 50 页上限。解析 `## Page N` 和 `**Total pages in PDF:** N`，保留页内抽取原文，移除 CLI 自行添加的扫描页占位符与图表失真提示。后者转换为 warnings，不能混入引用证据。

```text
{key,coverage:'fulltext'|'partial'|'abstract'|'metadata',
 pages:[{page:int,text:str,label:str}],abstract:str,total_pages:int|null,
 warnings:[str],fingerprint:str}
```

`page` 是从 1 起的 PDF 物理页，`label` 明写“PDF 物理页 N”。本层没有可靠印刷页映射，不推算印刷页码。达到页数/字符限制、正文稀少或部分页无文字时报告 partial；无正文时退到 abstract 或 metadata。扫描件会提示缺少文本层；不实施 OCR，不假定未提取出的页面没有内容。CLI 的 `no_pdf_attachment` 才触发无 PDF 降级；权限错误、模块缺失、不可读 PDF、超时、坏 JSON 都抛错。分页不连续或读取中总页数变化也抛错。

指纹为库身份与实际返回 evidence 的 SHA-256；它对应本次取得的内容及其覆盖说明，不表示读过未返回的页面。

## 现存 BGE-M3 索引

worker 运行于现有工具 Python，与应用 Python 隔离。stdin/stdout 各传一个 JSON；诊断走 stderr，异常经过密钥脱敏。索引路径和 collection name 从 zotero-cli 的语义检索配置（`~/.config/zotero-mcp/config.json` 的 `semantic_search`）读取，可用 `PAPER_ROULETTE_SEMANTIC_CONFIG` 指向已有配置文件，不修改原配置。路径未配置时用 `PAPER_ROULETTE_CHROMA_PATH`，再退回相对目录 `chroma_db`。

worker 仅用 `PersistentClient.get_collection` 与只读读取操作，不调用 `get_or_create_collection`、`create_semantic_search`、upsert、delete、reset、索引更新或重建。索引路径/SQLite 容器不存在则拒绝初始化。Chroma 客户端可能自行管理锁/WAL 等运行时文件，本适配层不提交索引内容变更。

种子模式直接读取该条目的现存 chunk embedding，无 embedding API 调用。多个种子块分别与每个候选块比较，条目距离取所有块对中的最小余弦距离。主题模式通过现有 `zotero_mcp.embeddings.registry` 构造配置中的既有服务，复用其配置的嵌入模型（如 `BAAI/bge-m3`）；拒绝隐式 default 模型，不下载或新增模型。不采用 CLI 不带分数的 JSON 结果伪造距离。

两种模式都读取完整现存向量，按条目聚合最低距离后再应用距离范围。远距离筛选不依赖 top-k 邻居截断。返回：

```text
{items:[{key,distance}],indexed_items,total_candidates,index_total_items,
 index_chunks,coverage,scored_items,matched_items,warnings,metric:'cosine_distance',
 full_candidate_scan:true,aggregation:'minimum_cosine_distance_across_chunk_pairs',
 query_source:'existing_seed_embeddings'|'configured_query_embedding',...}
```

`indexed_items` 是允许候选中实际有索引的条目数，`total_candidates` 是允许候选数，`coverage` 是两者比值。`matched_items` 是满足距离范围的条目数（排除种子本身）；`items` 是最终限量结果。索引覆盖不等于正文覆盖：既有每篇最多 20 块、扫描件和抽取失败都可能限制正文。每次检索返回此警告。

SiliconFlow 的 402/余额错误会如实成为 `IntegrationError`，不返回伪造分数、不退回另一模型，也不将失败解释为没有文献。

## 环境与验证

应用 Python：任意 Python 3.11+（需 `fastapi`、`uvicorn`、`httpx`、`pyyaml`）。
默认 CLI：`~/.local/bin/zotero-cli.exe`，可用 `PAPER_ROULETTE_ZOTERO_CLI` 覆盖。
工具 Python：需含 `chromadb` 与 `numpy` 的解释器，可用 `PAPER_ROULETTE_TOOL_PYTHON` 覆盖。
所有调用使用 argv 列表、`shell=False`、UTF-8、有限超时。key 仅接收 8 位大写字母数字；DOI 验证格式，语义 query 走 JSON stdin。无拼接 shell 命令。

实测要点（在一份约 700 条文献、190 个合集、11,000 余文本块的库上完成）：

- 完整题录与合集枚举成功，索引覆盖率 100%。
- 单篇证据读取成功并正确返回 `partial`（只读到部分页时）。
- 无 PDF 的条目正确退到 metadata（`pages=[]`、`total_pages=null`）；CLI 的真实无 PDF 错误码为 `no_pdf_attachment`。
- 种子检索完整评分全部候选，最近邻距离约 0.236，**无新增 embedding 请求**（直接复用索引里已有的向量）。
- 主题检索复用既有配置里的嵌入服务成功，未写库、未更新索引。

运行 mock 测试：

```powershell
python -m pytest tests/test_zotero.py -q -p no:cacheprovider --basetemp=.pytest-zotero
```

测试覆盖 summary/metadata 规范化、缓存与深拷贝、列表满限与分页截断错误、文库身份、证据分页/扫描/缺全文/字符限制、CLI 错误与密钥脱敏、argv 注入防护、DOI 显式幂等导入、语义 stdin 以及全候选远距/分块最低距离聚合。mock 测试不请求真实 AI 服务。
