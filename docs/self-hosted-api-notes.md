# 自备 API 连接的调研结论（2026-12-11）

依据：open-webui、Cherry Studio、LibreChat、SillyTavern、LobeChat、Jan、New API
七个仓库的源码原文（GitHub API 逐文件读取，非二手总结）。原始副本在
`.research/llm-settings/`，已加入 `.gitignore` —— 那是别人的代码，各自带许可证，
混进这个 Apache-2.0 仓库是许可问题。

## 直接采纳的四条

**1. 「测试连接」和「拉取模型列表」必须是两个动作。**
成熟项目普遍分开（Cherry 有两个独立 IPC：`model.list` 与 `model.check`）。
原因对本项目尤其要紧：**本工具的模型名是用户手填的**，`/models` 只能证明
「地址 + 密钥」，会给出「连接成功但模型名错」的假阳性。
已实现：`/api/settings/test` 走一次真实的最小 chat 调用；`/api/settings/models`
单独一个按钮，失败即退回手填、不阻断保存。

**2. Base URL 下方显示「最终会请求哪个 URL」。**
路径规则必须猜：OpenAI 类要 `/v1`，智谱是 `/api/paas/v4`，Azure 没有 `/v1`
且需要 `api-version` 查询参数。这类规则**必须配预览**，否则用户填对了地址却拿到
一个什么都不解释的 404。已实现：`/api/settings/preview` + 输入框下方的实时预览。

**3. 错误按「谁该去修」分档，而不是回传上游原文。**
LobeChat 的做法最系统（category + **attribution**: user/provider/harness/system）。
本项目不引入它 77 KB 的规则表，按 HTTP 状态码 + 连接错误分档即够：
`unauthorized`(401) / `forbidden`(403) / `model_or_path`(404) / `rate_limited`(429) /
`unreachable` / `timeout` / `bad_base_url` / `not_configured`。
**永不复述上游响应体**——它可能把密钥回显出来。

**4. 预填不覆盖用户已改过的值。**
New API 的 `nextTaskPluginBaseUrl` 语义：用户没改过就换默认，改过就保留用户的。
否则用户手填的地址会被下一次选择冲掉。

## 直接采纳并修掉一个真缺陷

**密钥脱敏不能靠裸 `str.replace`。** Cherry 的 `redaction.ts` 是单一来源，
其中一条判据值得抄：「secrecy cannot be inferred from key names
(e.g. DATABASE_URL carries credentials in the value while matching no sensitive name)」
——所以 `env`/`headers` 这类容器要 **fail closed 整个丢掉**，不能只看键名。

本项目原有实现正是裸 `str.replace`，实测（2026-12-11，再次复现）单字符密钥
`'k'` 会把 `{'kind': 'source', 'text': 'book keeping'}` 变成
`{'[REDACTED]ind': 'source', 'text': 'boo[REDACTED] [REDACTED]eeping'}`——
**连字段名都被改写**。损坏的审计比没有审计更糟：它正是记录工具做过什么的那个东西。

已实现 `paper_roulette/redact.py`，四层防御：按键名丢掉（fail-closed，与值无关）、
按类型丢掉容器、长的可配字面量替换（**下限 12 字符**，短的不换，否则又会破坏文本）、
已知令牌形态的正则兜底。

## 采纳但按本项目情况调整的

**Ollama / 本机服务**：容器化时 `localhost` 不通（Open WebUI 的 datalist 同时给
`host.docker.internal`）。本项目是本地桌面工具，`localhost` 是对的，所以不加那些别名，
但在服务列表里保留了 Ollama 与 LM Studio 两项本机预设。

**Azure**：Open WebUI 明确不做自动拉模型列表（必须手填 deployment 名）。
本项目同样：预设只给路径模板，`api-version` 由工具补。

## 明确没做的

- **没有引入任何第三方代码。** 调研只读源码，实现全部自己写（`redact.py` 是新写的）。
- **没有做 `#` 结尾表示「不要补 /v1」的语法**（Cherry 有）。本项目的规则用路径形态
  判断即可，多一个转义符号是给用户多一个要记的东西。
- **没有做多密钥轮询**（Cherry 的 `checkModelWithMultipleKeys`）。本项目一个服务一个
  密钥，用不上。

## 调研明确说「未找到实例」的四点（据实记录，不冒充有依据）

1. 「密钥只显示后四位」的严格实现——未找到。Cherry 是前 2 后 4，SillyTavern 是
   长度 ≤10 全遮、否则后 3 位。本项目沿用已有的「只写不读」策略（`is_set` + 掩码），
   不显示任何片段。
2. 自动探测 `/models` 不可用后切换替代端点的通用机制——未找到，各家都按 provider 硬编码。
3. 把四类错误全做成本地启发式判定的项目——未找到。成熟做法是要么回传上游原文，
   要么「上游文本 + 状态码」做规则分类。本项目采取后者。
4. Open WebUI 的系统性日志脱敏——未找到。
