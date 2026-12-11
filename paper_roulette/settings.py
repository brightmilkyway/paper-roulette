"""What the interface may change, and where each value came from.

The tool already took configuration from the environment, and fell back to
a DeepSeek Harness profile for the AI endpoint. That fallback is how this
user runs it, but it means the tool borrows credentials from another
program: someone who has never installed DSH has no working AI at all and
no way to give it one. A settings file is that way.

Precedence is environment, then the file, then the built-in default. The
environment wins because it is the deliberate, per-run choice — someone who
exported `PAPER_ROULETTE_AI_MODEL` for one command meant it. The file is
what a person saved in the interface.

Two things this module is careful about:

* Every field reports where its value came from. A settings page that
  shows a value without saying whether it is yours, the environment's or a
  default invites editing the wrong layer.
* An API key is never read back. The page shows whether one is set and
  from where, and only writes when given a new one — so a screenshot of
  the page is not a leak.

Changing a path cannot take effect in a running process that already
opened the old one, so each field says whether it applies at once.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: Fixed, and deliberately not inside the data directory: the data
#: directory is one of the things being configured, so a settings file
#: living there could not be found once it moved.
CONFIG_PATH = Path(os.environ.get('PAPER_ROULETTE_CONFIG') or ROOT / 'config.json')

#: `live` means a running process picks it up; `restart` means the value was
#: read when the process started and the interface must say so.
FIELDS = (
    {'key': 'ai.base_url', 'env': 'PAPER_ROULETTE_AI_BASE_URL', 'live': True,
     'group': 'AI 服务', 'label': '服务地址', 'kind': 'text',
     'placeholder': 'https://api.deepseek.com/v1',
     'help': '任何兼容 OpenAI 接口的服务都可以。留空则沿用 DSH 配置。'},
    {'key': 'ai.model', 'env': 'PAPER_ROULETTE_AI_MODEL', 'live': True,
     'group': 'AI 服务', 'label': '模型', 'kind': 'text',
     'placeholder': 'deepseek-flash',
     'help': '报告的所有分析都用这个模型。'},
    {'key': 'ai.api_key', 'env': 'PAPER_ROULETTE_AI_API_KEY', 'live': True,
     'group': 'AI 服务', 'label': 'API 密钥', 'kind': 'secret',
     'help': '只写不读。保存后不会再显示出来。'},
    {'key': 'zotero.data_dir', 'env': 'PAPER_ROULETTE_ZOTERO_DATA_DIR',
     'live': False, 'group': 'Zotero', 'label': '数据目录', 'kind': 'path',
     'placeholder': '留空则从语义索引配置推断',
     'help': '含 zotero.sqlite 与 storage 的目录。工具只读它。'},
    {'key': 'zotero.cli', 'env': 'PAPER_ROULETTE_ZOTERO_CLI', 'live': False,
     'group': 'Zotero', 'label': 'zotero-cli 位置', 'kind': 'path',
     'placeholder': 'zotero-cli',
     'help': '写入文献库的唯一通道。留空则用 PATH 里的 zotero-cli。'},
    {'key': 'zotero.app', 'env': 'PAPER_ROULETTE_ZOTERO_APP', 'live': True,
     'group': 'Zotero', 'label': 'Zotero 客户端位置', 'kind': 'path',
     'placeholder': 'zotero.exe 的完整路径',
     'help': '写库时需要 Zotero 正在运行；填了这里，界面才能提示并帮你打开它。'},
    {'key': 'zotero.tool_python', 'env': 'PAPER_ROULETTE_TOOL_PYTHON',
     'live': False, 'group': 'Zotero', 'label': '工具 Python', 'kind': 'path',
     'help': '装了 zotero-mcp-server 与 chromadb 的那个解释器，用于读语义索引。'},
    {'key': 'semantic.config', 'env': 'PAPER_ROULETTE_SEMANTIC_CONFIG',
     'live': False, 'group': '语义索引', 'label': '索引配置', 'kind': 'path',
     'help': 'zotero-mcp 的 config.json，工具从它反推索引位置。'},
    {'key': 'semantic.chroma', 'env': 'PAPER_ROULETTE_CHROMA_PATH',
     'live': False, 'group': '语义索引', 'label': '向量库目录', 'kind': 'path',
     'help': '留空则从上面的配置里推断。工具只读，不重建索引。'},
    {'key': 'data.dir', 'env': 'PAPER_ROULETTE_DATA_DIR', 'live': False,
     'group': '数据与导出', 'label': '工作数据目录', 'kind': 'path',
     'placeholder': str(ROOT / 'runtime-data'),
     'help': '探索记录、报告与缓存放这里。不含任何 Zotero 数据副本。'},
    {'key': 'export.dir', 'env': 'PAPER_ROULETTE_EXPORT_DIR', 'live': True,
     'group': '数据与导出', 'label': '报告导出目录', 'kind': 'path',
     'placeholder': str(Path.home() / 'Documents'),
     'help': '速刷报告另存为文件时的默认位置。留空则用浏览器下载。'},
    {'key': 'zotero.library_type', 'env': 'PAPER_ROULETTE_ZOTERO_LIBRARY_TYPE',
     'live': False, 'group': 'Zotero', 'label': '文库类型', 'kind': 'text',
     'placeholder': 'user',
     'help': 'user 是个人文库，group 是群组文库。群组文库还要填下面的群组编号。'},
    {'key': 'zotero.library_id', 'env': 'PAPER_ROULETTE_ZOTERO_LIBRARY_ID',
     'live': False, 'group': 'Zotero', 'label': '文库编号', 'kind': 'text',
     'placeholder': '0',
     'help': '个人文库填 0；群组文库填群组编号。'},
    {'key': 'app.port', 'env': 'PAPER_ROULETTE_PORT', 'live': False,
     'group': '数据与导出', 'label': '端口', 'kind': 'text',
     'placeholder': '3291',
     'help': '应用回答在哪个端口。改了要重启；启动脚本会用它。'},
    {'key': 'app.demo', 'env': 'PAPER_ROULETTE_DEMO', 'live': False,
     'group': '数据与导出', 'label': '演示模式', 'kind': 'bool',
     'help': '用合成数据替换真实库，截图与演示时用。'},
    # --- scale -------------------------------------------------------------
    #
    # Three knobs, not twenty. Each stage has its own output budget and they are
    # genuinely different sizes — an extraction answer is a long list, a
    # boundary check is a few fields — so they are scaled together rather than
    # offered as twenty numbers, which would be a config file with a form on it.
    #
    # Leaving a box empty uses the default. Typing 0 removes that limit. The two
    # are different actions and the help text says so, because "clear it to undo"
    # and "set it to zero to lift the ceiling" are easy to confuse.
    {'key': 'limits.source_chars', 'env': 'PAPER_ROULETTE_SOURCE_CHARS', 'live': True,
     'group': '规模与上限', 'label': '单篇原文字符上限', 'kind': 'text',
     'placeholder': '90000',
     'help': '一篇论文最多读多少字符。默认 90000；实测语料里最长的一篇 81730，'
             '所以默认值没有截断过。书稿或长论文可调大，代价是抽取分片变多、耗时变长。'
             '填 0 = 不限。'},
    {'key': 'limits.input_chars', 'env': 'PAPER_ROULETTE_INPUT_CHARS', 'live': True,
     'group': '规模与上限', 'label': '单次请求字符上限', 'kind': 'text',
     'placeholder': '16000',
     'help': '一次请求最多发多少字符。这是一道闸：超了会在本地拒绝并告诉你，'
             '而不是发出去被服务端悄悄截断。填 0 会撤掉这道闸，'
             '超长请求将直接发出——返回什么由服务商决定，'
             '包括「截断了但还能解析」因而被当成功结果采用的那种答案。'
             '不知道填多少时，用下面的「测量可用输入长度」实测一次；'
             '它会在几档长度上各埋三个标记，'
             '只回报你的服务实际完整读入的那个数。'},
    {'key': 'limits.output_tokens', 'env': 'PAPER_ROULETTE_OUTPUT_TOKENS', 'live': True,
     'group': '规模与上限', 'label': '输出长度倍数', 'kind': 'text',
     'placeholder': '1.0',
     'help': '各阶段输出上限的倍数。默认 1.0。实测这些上限从没被用满过'
             '（写作阶段用掉 8000 里的 935–1511），所以调大通常不会让报告变长；'
             '报告偏短另有原因。填 0 = 不限，由服务商决定。'}
)

FIELD_BY_KEY = {field['key']: field for field in FIELDS}

SECRET_KEYS = {field['key'] for field in FIELDS if field['kind'] == 'secret'}

#: Known OpenAI-compatible endpoints, so the common case is a choice rather than
#: a URL someone has to look up. Each entry is a *suggestion*: the fields stay
#: free text, and a provider not listed here works the same way.
#:
#: `path` is what belongs in the base-URL box. Two shapes exist and the
#: difference is the one that actually catches people out: OpenAI-style services
#: want the version segment in the path (`/v1`, Zhipu's `/api/paas/v4`), while
#: Ollama served locally wants it too but on a localhost address. The endpoint
#: builder handles both — measured 2026-12-11 — but the box still has to be
#: filled correctly in the first place, which is what this list is for.
#:
#: Only endpoints whose OpenAI-compatible chat route is documented are listed. A
#: wrong entry here is worse than no entry: it produces a 404 that looks like the
#: user's mistake.
PROVIDERS = (
    {'id': 'deepseek', 'name': 'DeepSeek', 'path': 'https://api.deepseek.com/v1',
     'model': 'deepseek-chat', 'note': '官方接口，模型名如 deepseek-chat、deepseek-reasoner。'},
    {'id': 'openai', 'name': 'OpenAI', 'path': 'https://api.openai.com/v1',
     'model': 'gpt-4o-mini', 'note': '官方接口。'},
    {'id': 'moonshot', 'name': '月之暗面 Kimi', 'path': 'https://api.moonshot.cn/v1',
     'model': 'moonshot-v1-8k', 'note': '官方接口。'},
    {'id': 'zhipu', 'name': '智谱 GLM', 'path': 'https://open.bigmodel.cn/api/paas/v4',
     'model': 'glm-4-flash',
     'note': '路径是 /api/paas/v4，不是 /v1；旧版本会拼错，现在按你填的路径走。'},
    {'id': 'dashscope', 'name': '阿里通义千问',
     'path': 'https://dashscope.aliyuncs.com/compatible-mode/v1',
     'model': 'qwen-plus', 'note': '兼容模式地址。'},
    {'id': 'siliconflow', 'name': '硅基流动 SiliconFlow', 'path': 'https://api.siliconflow.cn/v1',
     'model': '', 'note': '模型名形如 Qwen/Qwen2.5-7B-Instruct，可用下面的「读取模型列表」。'},
    {'id': 'openrouter', 'name': 'OpenRouter', 'path': 'https://openrouter.ai/api/v1',
     'model': '', 'note': '模型名形如 vendor/model，可用「读取模型列表」。'},
    {'id': 'ollama', 'name': 'Ollama（本机）', 'path': 'http://localhost:11434/v1',
     'model': 'llama3.2',
     'note': '本机跑模型。需要在 ollama 里先 pull 过模型；密钥随便填一个非空值即可。'},
    {'id': 'lmstudio', 'name': 'LM Studio（本机）', 'path': 'http://localhost:1234/v1',
     'model': '', 'note': '本机跑模型，先在 LM Studio 里启动本地服务。'},
    {'id': 'azure', 'name': 'Azure OpenAI',
     'path': 'https://<资源名>.openai.azure.com/openai/deployments/<部署名>',
     'model': '', 'note': '路径填到部署名为止，版本参数由工具补上。密钥用 Azure 的 key。'},
    {'id': 'custom', 'name': '其他（自己填）', 'path': '', 'model': '',
     'note': '任何兼容 OpenAI /chat/completions 的服务。填服务地址的根路径即可，'
             '工具会按路径判断要不要补 /v1。'},
)

PROVIDER_BY_ID = {row['id']: row for row in PROVIDERS}


#: Environment variable names this module filled in itself, from the file.
#: A name here is not the caller's doing, so it must not outrank the file —
#: otherwise a value laid in at startup would shadow the saved value that
#: replaced it, and the page would credit the environment for it.
_LAID_IN: set[str] = set()


class SettingsError(Exception):
    def __init__(self, message: str, code: str = 'settings_error'):
        super().__init__(message)
        self.code = code


def _as_bool(value) -> bool:
    return str(value).strip().lower() in ('1', 'true', 'yes', 'on')


def read_file() -> dict:
    """The saved settings, or an empty set if there are none yet.

    A corrupt file is reported rather than silently replaced: it may hold
    the only copy of an API key.
    """
    if not CONFIG_PATH.exists():
        return {}
    try:
        stored = json.loads(CONFIG_PATH.read_text(encoding='utf-8'))
    except (ValueError, OSError) as exc:
        raise SettingsError('设置文件读不出来（%s）：%s' % (CONFIG_PATH, exc),
                            'settings_unreadable') from exc
    return stored if isinstance(stored, dict) else {}


def _clean(key: str, value):
    field = FIELD_BY_KEY.get(key)
    if field is None:
        return None
    if field['kind'] == 'bool':
        return bool(value)
    text = '' if value is None else str(value).strip()
    return text


def effective(key: str):
    """(value, source) for one setting, environment first."""
    field = FIELD_BY_KEY.get(key)
    if field is None:
        raise SettingsError('没有这个设置项：%s' % key, 'unknown_setting')
    env_name = field['env']
    if (env_name and env_name not in _LAID_IN
            and os.environ.get(env_name) not in (None, '')):
        raw = os.environ[env_name]
        return (_as_bool(raw) if field['kind'] == 'bool' else str(raw)), 'env'
    stored = read_file().get(key)
    if stored not in (None, ''):
        return _clean(key, stored), 'settings'
    if field['kind'] == 'bool':
        return False, 'default'
    return '', 'default'


def value_of(key: str, default=None):
    """Just the value, for the code paths that do not care where it came from."""
    try:
        found, _source = effective(key)
    except SettingsError:
        return default
    return default if found in (None, '') else found


def env_for_child() -> dict:
    """The settings, as environment variables, for subprocesses.

    The worker scripts are launched as separate processes and read the
    environment, so a setting saved in the interface has to be handed to
    them explicitly or the workers would keep using the defaults.
    """
    out = {}
    for field in FIELDS:
        if not field['env']:
            continue
        found = value_of(field['key'])
        if found in (None, ''):
            continue
        out[field['env']] = '1' if (field['kind'] == 'bool' and found) else str(found)
    return out


def apply_to_environment() -> list:
    """Lay the saved settings into `os.environ`, without overriding it.

    Called once when the app starts. Modules that read a path from the
    environment keep working unchanged, and workers inherit the values
    because the environment is what they are handed.

    Returns the names it filled in, which is what the startup log says.
    """
    filled = []
    for name, value in env_for_child().items():
        if os.environ.get(name):
            continue  # a real environment variable wins
        os.environ[name] = value
        _LAID_IN.add(name)
        filled.append(name)
    return filled


def refresh_live() -> list:
    """Push the values that can change at runtime into the environment.

    `apply_to_environment` uses `setdefault` because it runs at startup and
    must not clobber anything exported. After a save the saved value has to
    win over the value that was laid in earlier, so this overwrites — but
    only for fields marked live, and it reads through `value_of`, so a real
    environment variable still wins over the file.
    """
    touched = []
    for field in FIELDS:
        if not field.get('live') or not field['env']:
            continue
        stored = read_file().get(field['key'])
        if stored in (None, ''):
            # Cleared here. If we were the ones who set it, take it back
            # out; if the caller exported it, leave theirs in place.
            if field['env'] in _LAID_IN:
                os.environ.pop(field['env'], None)
                _LAID_IN.discard(field['env'])
        else:
            found = _clean(field['key'], stored)
            os.environ[field['env']] = ('1' if found else '0') if field['kind'] == 'bool' \
                else str(found)
            _LAID_IN.add(field['env'])
        touched.append(field['key'])
    return touched


def describe() -> dict:
    """Every setting with its value, where it came from, and what it does.

    Secrets report presence and origin only. A settings page is a screen
    someone may show another person.
    """
    groups: dict[str, list] = {}
    for field in FIELDS:
        found, source = effective(field['key'])
        entry = {
            'key': field['key'], 'label': field['label'], 'kind': field['kind'],
            'help': field.get('help', ''), 'placeholder': field.get('placeholder', ''),
            'source': source, 'live': bool(field.get('live')),
            'env': field['env'],
        }
        if field['kind'] == 'secret':
            entry['value'] = ''
            entry['is_set'] = bool(found)
        elif field['kind'] == 'bool':
            entry['value'] = bool(found)
        else:
            entry['value'] = found or ''
        groups.setdefault(field['group'], []).append(entry)
    return {
        'path': str(CONFIG_PATH),
        'exists': CONFIG_PATH.exists(),
        'groups': [{'name': name, 'fields': items} for name, items in groups.items()],
        # Suggestion list for the AI fields, so the common case is a choice
        # rather than a URL to look up. The fields stay free text.
        'providers': [dict(row) for row in PROVIDERS],
    }


def save(values: dict) -> dict:
    """Write the settings given, leaving the rest alone.

    An empty string clears a setting, which puts the environment or the
    default back in charge. A secret that is absent is left untouched, so
    saving the page without retyping the key does not erase it.
    """
    if not isinstance(values, dict):
        raise SettingsError('设置内容必须是一个对象。', 'bad_settings')
    stored = read_file()
    unknown = [key for key in values if key not in FIELD_BY_KEY]
    if unknown:
        raise SettingsError('不认识的设置项：%s' % '、'.join(sorted(unknown)[:5]),
                            'unknown_setting')

    changed = []
    for key, raw in values.items():
        field = FIELD_BY_KEY[key]
        if field['kind'] == 'secret' and raw in (None, ''):
            continue  # absent means "do not touch"
        if field['kind'] == 'bool':
            stored[key] = bool(raw)
        else:
            text = '' if raw is None else str(raw).strip()
            if text:
                stored[key] = text
            else:
                stored.pop(key, None)
        changed.append(key)

    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(stored, ensure_ascii=False, indent=2) + '\n',
                           encoding='utf-8')
    return {'saved': sorted(changed), 'path': str(CONFIG_PATH),
            'needs_restart': sorted(key for key in changed
                                    if not FIELD_BY_KEY[key].get('live'))}
