# OneNote → Obsidian 迁移评估

2026-12-03 实测。结论先行：**迁移成本主要不在文字，而在附件、手写和自由排版**。实际样本里的体积分布极不均匀，通常有一个笔记本占掉九成。

## 一、实际会遇到的数据形态

在真实的 OneNote 库上实测，迁移要处理的数据长这样：

| 项目 | 形态 |
|---|---|
| 笔记本 | 多个，全部同步在 OneDrive（`d.docs.live.net/...`） |
| 本地备份 | 二十余个 `.one`，合计数百 MB |
| 分布 | 极不均匀：某个笔记本可能占九成体积，多半是扫描件、图片或手写墨迹，不是文字 |
| 文字部分 | 往往只有几 MB |

**体积分布是关键**：它决定了迁移的真实成本不在"搬"，而在"搬完之后有多少东西要人工重看"。

## 二、格式的硬约束（这一步决定成败）

OneNote 的 `.one` 有两套互不兼容的容器：

| 容器 | 谁写的 | 谁能读 |
|---|---|---|
| 经典 rev-store（MS-ONESTORE） | 桌面版 OneNote 存到本地磁盘 | 少数工具，如 pyOneNote |
| 替代打包（MS-FSSHTTPB） | OneDrive / SharePoint 下载笔记本文件夹时的 zip | 转换工具普遍只认这个 |

**实测证据**：拿本地备份目录里的一个 `.one` 文件喂给纯 Python 转换器 `rans0r/onenote-to-markdown`，报错退出：

```
not a OneNote alternative-packaging file (guidFileFormat=109add3f-911b-49f5-a5d0-1791edc8aed8)
```

那个 GUID 就是桌面版经典 rev-store 容器的标识。也就是说：**直接拿本地备份文件去转，转不了**。必须走导出或云端下载。

## 三、可行的三条路（按推荐顺序）

### 路 1：Obsidian 官方 Importer 插件（推荐）

- 仓库 `obsidianmd/obsidian-importer`，**MIT**，1922 star，2026-11-29 仍在更新。免费。
- 支持两种输入：① 登录 Microsoft 账号直接读 OneDrive 上的笔记本；② 读 `.onepkg` / `.one` 导出文件（不需要账号、不需要联网）。
- 官方文档：<https://obsidian.md/help/import/onenote>

导出步骤（OneNote 桌面版，你装的正是这个版本）：

1. OneNote 里打开要导出的笔记本
2. **文件 → 导出**
3. 「导出当前」选 **笔记本**
4. 格式选 **OneNote 包 (\*.onepkg)**
5. 选保存位置，导出
6. 每个笔记本重复一次

然后在 Obsidian 里：设置 → 第三方插件 → 装 **Importer** → 文件格式选 Microsoft OneNote → 选 `.onepkg` → 勾选要导入的分区 → 导入。

**结果**：每个分区变成一个文件夹，每页变成一个 Markdown 笔记。创建/修改时间进 front matter。

### 路 2：onenote-to-markdown（纯 Python，无依赖）

- 仓库 `rans0r/onenote-to-markdown`，**MIT**，纯 Python **零依赖**（实测 `dependencies = []`），Python 3.9+。
- 但**只认 MS-FSSHTTPB**（云端下载格式）。所以要先在 OneDrive 网页版把笔记本文件夹下载成 zip，再跑：

```bash
python -m onenote_to_markdown "解压后的笔记本文件夹" -o notes --tidy
```

### 路 3：OneNote Md Exporter（需 OneNote + Word 同时装着）

- 走 COM 接口把页面发布成 .docx 再用 Pandoc 转 Markdown。
- **本机实测不通**：OneNote 的 COM 类型库注册有故障（`GetHierarchy` 报「库没有注册」，makepy 生成成功但调用仍失败），所以这条路需要先修好 Office 的注册。

## 四、会丢什么（照实说）

Markdown 是线性文本格式，OneNote 是自由画布。以下内容**必然丢失或降级**：

- **手写与墨迹**：变成图片，不可编辑、不可搜索
- **自由排版**：文本框的绝对位置没了，内容按从上到下重排
- **字体、颜色、背景、模板、网格线**
- **页面密码**（有密码的页面导不出来）
- **部分复杂表格**：嵌套表格、合并单元格会塌成简单结构
- **OneNote 内部链接**：保留成 URL，不会变成 Obsidian 的双链

**如果某个笔记本里大量是扫描件和手写，迁移后它们会变成一堆图片文件**——文字能搜，墨迹不能。

## 五、成本估算

| 环节 | 估时 | 说明 |
|---|---|---|
| 导出各笔记本为 .onepkg | 15–30 分钟 | 要一个个点，体积大的那个会慢 |
| Importer 导入 | 20–60 分钟 | 取决于页数与图片数 |
| 事后修补 | **数小时到数天** | 手写、排版、表格、断链 |
| 心理成本 | 中 | 迁移期间 OneNote 不能停用，两套并存一段时间 |

**最大的不确定性是「事后修补」**。文字笔记几乎零损耗；带墨迹和复杂排版的页面基本要人工重看一遍。

## 六、建议

**先别整体迁。** 理由：

1. 痛点如果是「工具的产出进不去笔记系统」，用 HTML 粘贴已经能解决，不需要迁整个库来达成。
2. 迁移的收益（双链、文件可控）和成本（数百 MB、大量墨迹、数小时修补）需要自行权衡，但**不必现在决定**。
3. 现在导出的 Markdown 已经带了 YAML front matter（标题、时间、文献 key、材料范围、模型），**将来真迁的时候可以直接放进 Obsidian 库**，不返工。

**如果确实要迁，从体积最小的笔记本开始试点**，跑通了再动大的那个。

**一个折中做法**：新东西一律以 Markdown 为准（Paper Roulette 的直接导出），OneNote 只当历史存档逐步搬。这样迁移成本被摊平，且不阻塞当下使用。
