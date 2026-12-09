"""演示模式：用合成假数据顶替 Zotero 网关与 AI 分析器。

设计目标：应用在没有真实 Zotero 库、没有 AI 凭据的环境下也能完整跑起来，
用于公开仓库的 README 截图与他人试用。

**本模块中的所有文献都是编造的。** 标题、作者、期刊、DOI、摘要、正文片段
全部为虚构内容，不来自任何真实论文、真实合集或真实 Zotero 库。DOI 使用
`10.0000/demo.*` 保留前缀（0000 为测试保留段），永远解析不到真实文献。

对外接口与真实模块一一对应，可直接顶替：
  - `DemoGateway`  -> `paper_roulette.zotero.ZoteroGateway`
  - `DemoAnalyzer` -> `paper_roulette.analysis.Analyzer`
  - `demo_map()`   -> `paper_roulette.map_routes.merge_map()` 的输出
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import random
import re

from .zotero import IntegrationError

__all__ = [
    "DEMO_PAPERS", "DEMO_COLLECTIONS", "DEMO_TRANSLATIONS",
    "DEMO_CLUSTERS", "DemoGateway", "DemoAnalyzer", "demo_map",
]

# ---------------------------------------------------------------------------
# 主题分组（演示用的假聚类）
# ---------------------------------------------------------------------------

#: 每个聚类一条中文标签，仅用于演示图上的分组说明。
DEMO_CLUSTERS = (
    ("认知诗学", "认知诗学与文学感受的机制化描述"),
    ("数字人文", "数字人文方法与文本基础设施"),
    ("平台研究", "平台治理、内容劳动与可见性"),
    ("比较法", "比较法域与程序、证据问题"),
    ("叙事学", "叙事结构、时间与媒介形态"),
    ("翻译学", "翻译过程、术语与机器辅助"),
    ("媒介考古", "媒介物质性与旧技术"),
)

_CLUSTER_NAMES = tuple(name for name, _ in DEMO_CLUSTERS)

# ---------------------------------------------------------------------------
# 假文献数据
# ---------------------------------------------------------------------------

# (key, cluster_id, title, authors, year, journal, doi, abstract, collections, tags)
_RAW = (
    # --- 0 认知诗学 ---------------------------------------------------------
    ("DEMO0001", 0, "感知迟滞与意象序列：认知诗学中的时间性描写模型",
     ("林昭", "陈屿"), 2023, "诗学与认知研究", "10.0000/demo.2023.001",
     "本文把文学中的时间描写拆解为感知迟滞、意象接续与叙述压缩三个可观察环节，"
     "并提出一个可在小样本语料上检验的描述模型。模型只处理文本内部的顺序关系，"
     "不预设读者的心理状态。论文用一个自建的小型语料演示了三个环节的标注流程，"
     "并讨论了该模型在翻译转换中的失效边界。",
     ("DEMOC002",), ("认知诗学", "时间性", "描写理论")),
    ("DEMO0002", 0, "通感与转喻的层级关系：感官迁移结构的类型学尝试",
     ("赵慕青",), 2022, "诗学与认知研究", "10.0000/demo.2022.002",
     "以往对通感的讨论多停留在举例层面。本文按迁移方向与通道数量重建了一个两层类型学，"
     "并说明为什么同一段落内可以出现多重迁移叠加。论文只用若干自拟的短例说明标注规则，"
     "没有进行大规模统计，也没有对既有理论的效力作出评判。",
     ("DEMOC002",), ("认知诗学", "通感", "类型学")),
    ("DEMO0003", 0, "阅读预期的先行结构：章节顺序对读者判断的调节效应",
     ("王砚舟", "沈未名"), 2024, "诗学与认知研究", "10.0000/demo.2024.003",
     "本文考察叙述顺序作为实验变量时，如何改变读者对人物可靠性的初步判断。"
     "研究采用自拟的短篇文本与重排版本，报告的是设计意图与操作过程，而非稳定的效应量。"
     "作者强调这类顺序效应在长篇文本中会被叙事节奏覆盖，结论不可外推。",
     ("DEMOC002",), ("认知诗学", "阅读过程", "实验设计")),
    ("DEMO0004", 0, "文学感受的量化边界：情绪标注信度下降的三个来源",
     ("顾清和", "陆延川"), 2021, "文献计量快报", "10.0000/demo.2021.004",
     "本文汇总了自建标注实验中情绪标签信度下降的三类常见来源，说明它们如何在同一批语料上互相放大。"
     "论文的重点是标注流程的排错，而非提出新的情感模型。所有数据来自演示用的合成样本。",
     ("DEMOC002", "DEMOC008"), ("认知诗学", "标注", "信度")),
    # --- 1 数字人文 ---------------------------------------------------------
    ("DEMO0005", 1, "语料库建设的可复现性成本：从文档采编到版本留痕",
     ("苏怀远", "孟知微"), 2023, "数字人文评论", "10.0000/demo.2023.005",
     "本文以一个虚构的语料库项目为线索，梳理从原始文档采集到版本留痕的完整链条，"
     "并逐项估算各项决策的人工成本。作者认为，可复现性的瓶颈不在算法而在元数据记录，"
     "并给出三份最低限度的留痕模板。文中所有项目名与规模均为示例。",
     ("DEMOC003",), ("数字人文", "语料库", "可复现性")),
    ("DEMO0006", 1, "标注众包的激励错配：质量与数量的取舍如何被设计出来",
     ("邵彦章",), 2022, "数字人文评论", "10.0000/demo.2022.006",
     "本文从激励结构出发分析众包标注中常见的质量下滑问题，指出任务拆分与计件方式之间的因果链。"
     "论证基于一组自拟的任务设定与作者设计的对照流程，不涉及任何真实平台的运行数据。",
     ("DEMOC003",), ("数字人文", "众包", "标注质量")),
    ("DEMO0007", 1, "文本编码中的版本漂移：同一底本的三次重编为何不可互换",
     ("韩雨棠", "唐见山"), 2024, "数字人文评论", "10.0000/demo.2024.007",
     "本文讨论同一批底本在三次重编后产生的编码差异，指出差异来自切分规则与段落保留策略，"
     "而非编码者个人偏好。作者给出了一套用于判断两版是否可比的检查清单。"
     "材料为演示用的合成版本记录。",
     ("DEMOC003",), ("数字人文", "编码", "版本管理")),
    ("DEMO0008", 1, "人文计算的解释性缺口：可视化结果如何回到论证链",
     ("卢星野",), 2023, "计算叙事学刊", "10.0000/demo.2023.008",
     "本文指出，人文计算项目常在可视化环节与论证环节之间留下断层，导致图表无法被引用为证据。"
     "作者提出在流水线中保留论证元数据的做法，并用两个虚构项目的流程图说明其接口设计。"
     "论文不评价任何具体的可视化工具。",
     ("DEMOC003", "DEMOC007"), ("数字人文", "可视化", "论证链")),
    # --- 2 平台研究 ---------------------------------------------------------
    ("DEMO0009", 2, "可见性的分配：推荐机制对长尾内容曝光的间接影响",
     ("叶舟", "秦鹤鸣"), 2023, "平台文化季刊", "10.0000/demo.2023.009",
     "本文从内容供给侧的视角分析推荐机制如何间接影响长尾内容的曝光机会，"
     "并区分直接排序作用与间接反馈作用。论证基于作者构造的模拟环境，"
     "所得数值只用于说明机制方向，不代表任何真实平台的实际表现。",
     ("DEMOC004",), ("平台研究", "推荐机制", "可见性")),
    ("DEMO0010", 2, "内容劳动的自评循环：平台反馈如何重塑创作者的风险判断",
     ("温砚秋",), 2022, "平台文化季刊", "10.0000/demo.2022.010",
     "本文讨论创作者在获得平台反馈后如何调整风险判断，并提出自评循环这一描述性概念。"
     "材料来自作者自拟的访谈提纲与虚构的访谈记录片段，用以说明概念而非支持经验结论。",
     ("DEMOC004",), ("平台研究", "内容劳动", "反馈")),
    ("DEMO0011", 2, "规则变更的叙述方式：平台公告如何被阅读与再解释",
     ("江砚白", "白露微"), 2024, "平台文化季刊", "10.0000/demo.2024.011",
     "本文以一组虚构的公告文本为材料，比较三种公告写法在读者解释中的差别，"
     "并指出模糊措辞如何留下解释空间。论文只做文本层面的比较，不涉及对任何真实平台公告的评述。",
     ("DEMOC004",), ("平台研究", "平台治理", "话语分析")),
    ("DEMO0012", 2, "创作工具的介入深度：从辅助书写到协作代理的分层",
     ("裴松言", "汪秉文"), 2023, "平台文化季刊", "10.0000/demo.2023.012",
     "本文把生成式工具在创作流程中的介入分为四层，并说明各层在责任归属上的差别。"
     "分层框架来自作者对若干虚构工作流的整理，例子均为演示用途而构造。",
     ("DEMOC004", "DEMOC007"), ("平台研究", "创作工具", "责任")),
    # --- 3 比较法 -----------------------------------------------------------
    ("DEMO0013", 3, "证据可采性的程序张力：跨境电子数据调取的三种路径比较",
     ("蒋照临", "沈寄北"), 2023, "比较法研究集刊", "10.0000/demo.2023.013",
     "本文在虚构的甲、乙、丙三种法域设定下，比较电子数据跨境调取的三条程序路径在期限与救济上的差异。"
     "论证为结构化对照，不针对任何真实法域的现行规则，也不构成法律意见。",
     ("DEMOC005",), ("比较法", "证据法", "跨境调取")),
    ("DEMO0014", 3, "同一术语的域外移用：管辖连接点的重构及其副作用",
     ("严溯",), 2022, "比较法研究集刊", "10.0000/demo.2022.014",
     "本文讨论同一法律术语在不同法域被移用后，其构成要件解释随之变化的问题，"
     "并以两个虚构术语为例说明重构带来的程序副作用。分析限于概念层面。",
     ("DEMOC005",), ("比较法", "术语", "管辖")),
    ("DEMO0015", 3, "判决书说理的跨法域可读性：结构差异对理解成本的影响",
     ("岑若川", "褚安平"), 2024, "比较法研究集刊", "10.0000/demo.2024.015",
     "本文比较三类虚构判决书的说理结构，分析结构差异如何影响跨法域读者的理解成本。"
     "文中所用文本为作者编写的示例文书，不对应任何真实案件。",
     ("DEMOC005",), ("比较法", "判决书", "说理")),
    ("DEMO0016", 3, "程序保障的移植限度：一种新型听证形式的三种改造方案",
     ("施清晏", "毕南星"), 2023, "比较法研究集刊", "10.0000/demo.2023.016",
     "本文以新设的听证形式为对象，比较三种移植改造方案在当事人参与权上的差异，"
     "并指出其中一种方案在程序上难以与本域制度衔接。方案为教学示例而设。",
     ("DEMOC005", "DEMOC009"), ("比较法", "正当程序", "移植")),
    # --- 4 叙事学 -----------------------------------------------------------
    ("DEMO0017", 4, "非线性叙事的因果链重建：读者推断的最小单位",
     ("邬子谦",), 2023, "叙事文化研究", "10.0000/demo.2023.017",
     "本文提出在线性顺序被打破时，读者重建因果链所需的最小推断单位，"
     "并用一组自拟的短篇结构说明该单位的粒度。作者指出该单位随叙事视角切换而变化。",
     ("DEMOC006",), ("叙事学", "非线性", "因果链")),
    ("DEMO0018", 4, "叙述声音的距离调节：转述与引语之间的语气落差",
     ("闻岱", "裴松言"), 2022, "叙事文化研究", "10.0000/demo.2022.018",
     "本文分析转述与直接引语之间的语气落差如何被读者感知为叙述距离的变化，"
     "并给出三种常见的调节手段。例子均为虚构文本中的构造片段。",
     ("DEMOC006",), ("叙事学", "叙述声音", "距离")),
    ("DEMO0019", 4, "互动叙事的分支等价性：不同路径能否承载同一解释",
     ("秦鹤鸣", "汪秉文"), 2024, "计算叙事学刊", "10.0000/demo.2024.019",
     "本文提出互动叙事的分支等价性问题：若不同路径承载的解释不相同，则分支设计本身构成作者立场。"
     "论文用一个自建的分支图说明该问题的检验方法，并讨论了等价性判断的模糊地带。",
     ("DEMOC006", "DEMOC007"), ("叙事学", "互动叙事", "分支")),
    ("DEMO0020", 4, "时间标记的省略：留白作为叙事压缩的隐性装置",
     ("沈未名", "温砚秋"), 2021, "计算叙事学刊", "10.0000/demo.2021.020",
     "本文讨论时间标记被省略时叙述如何仍维持时间感，并提出把留白当作压缩装置处理的分析视角。"
     "材料来自作者编写的短篇片段，用于说明省略的三种类型。",
     ("DEMOC006",), ("叙事学", "时间", "留白")),
    # --- 5 翻译学 -----------------------------------------------------------
    ("DEMO0021", 5, "机器辅助翻译中的不确定标注：把译文的风险写进数据",
     ("叶舟", "邵彦章"), 2023, "翻译学论丛", "10.0000/demo.2023.021",
     "本文提出在机器辅助翻译产出中保留不确定性标注的做法，说明它如何改变译后编辑的工作顺序。"
     "论证基于作者设计的标注格式与虚构的处理流程，不针对任何具体翻译系统作评价。",
     ("DEMOC001",), ("翻译学", "机器辅助", "不确定性")),
    ("DEMO0022", 5, "术语一致性的代价：在长篇翻译中维持同一译名的成本结构",
     ("赵慕青", "蒋照临"), 2022, "翻译学论丛", "10.0000/demo.2022.022",
     "本文估算长篇翻译中维持术语一致所需的人工投入，并讨论术语表粒度与成本之间的取舍。"
     "全部测算基于作者设定的假想规模，不对应任何真实出版项目。",
     ("DEMOC001",), ("翻译学", "术语", "成本")),
    ("DEMO0023", 5, "源语文本可读性作为前置条件：翻译任务描述的常见缺口",
     ("孟知微",), 2024, "翻译学论丛", "10.0000/demo.2024.023",
     "本文指出，任务说明中缺少源语可读性信息时，译者的判断成本被系统性低估。"
     "作者提出在任务模板中加入三项必填字段，并用虚构案例说明其效果。",
     ("DEMOC001",), ("翻译学", "任务描述", "可读性")),
    ("DEMO0024", 5, "译注作为证据装置：补足文化负载信息的边界",
     ("卢星野", "白露微"), 2023, "翻译学论丛", "10.0000/demo.2023.024",
     "本文讨论译注在何种情况下构成可核查的证据，而不是作者的偏好陈述，"
     "并给出一套判断译注必要性的提问清单。例子为自拟文本。",
     ("DEMOC001", "DEMOC008"), ("翻译学", "译注", "证据")),
    # --- 6 媒介考古 ---------------------------------------------------------
    ("DEMO0025", 6, "旧媒介的物质痕迹：打印稿与手写稿的版面差异及其阅读后果",
     ("顾清和", "岑若川"), 2022, "媒介考古学报", "10.0000/demo.2022.025",
     "本文以虚构的两组排版样本为材料，比较打印稿与手写稿在版面密度与批注位置上的差别，"
     "并讨论这些差别如何影响读者的回看路径。作者不涉及任何具体历史事件。",
     ("DEMOC010",), ("媒介考古", "版面", "阅读")),
    ("DEMO0026", 6, "载体更替与阅读速度：一次假想的格式转换带来的节奏变化",
     ("唐见山", "闻岱"), 2023, "媒介考古学报", "10.0000/demo.2023.026",
     "本文以一次格式转换为设定的假想实验，讨论换行规则与页边距变化对阅读速度的可能影响，"
     "并说明为什么这类影响难以用单一指标刻画。所有测量值均为示意。",
     ("DEMOC010",), ("媒介考古", "载体", "阅读速度")),
    ("DEMO0027", 6, "手写痕迹的层累：同一份文书上不同时期批注的辨识方法",
     ("严溯", "施清晏"), 2024, "媒介考古学报", "10.0000/demo.2024.027",
     "本文给出一套用于辨识同一文书上不同时期批注的描述性方法，包括墨色、落笔方向与位置三方面线索。"
     "所举文书为虚构的示例。",
     ("DEMOC010", "DEMOC009"), ("媒介考古", "批注", "辨伪")),
    ("DEMO0028", 6, "技术谱系中的断裂点：旧设备停产后使用习惯的残余",
     ("韩雨棠", "毕南星"), 2021, "媒介考古学报", "10.0000/demo.2021.028",
     "本文讨论设备停产后使用习惯如何以残余形式保留，并提出用操作痕迹而非功能清单来描述这种残余。"
     "案例为作者构造的演示材料。",
     ("DEMOC010",), ("媒介考古", "技术史", "使用习惯")),
)

_COLLECTION_ROWS = (
    ("DEMOC001", "翻译学论丛", None),
    ("DEMOC002", "认知诗学", None),
    ("DEMOC003", "数字人文", None),
    ("DEMOC004", "平台研究", None),
    ("DEMOC005", "比较法", None),
    ("DEMOC006", "叙事学", None),
    ("DEMOC007", "计算人文", "DEMOC003"),
    ("DEMOC008", "方法论笔记", None),
    ("DEMOC009", "跨域案例", None),
    ("DEMOC010", "媒介考古", None),
)

_LIBRARY = {"type": "user", "id": 0}


def _demo_item_type(key: str, journal: str) -> str:
    """The demo library holds several kinds of work, so the type picker has
    something to show. The assignment is deterministic in the key.

    Most entries are journal articles; a minority are books, chapters,
    theses, reports or documents, which is roughly the shape of a real
    humanities library and keeps the counts uneven in a believable way.
    """
    name = str(journal or "")
    if "会议" in name or "Conference" in name:
        return "conferencePaper"
    if "丛书" in name or "Handbook" in name or "手册" in name:
        return "book"
    if "年报" in name or "Report" in name:
        return "report"
    tail = int(str(key)[-2:]) if str(key)[-2:].isdigit() else 0
    if tail % 7 == 3:
        return "book"
    if tail % 11 == 5:
        return "thesis"
    if tail % 13 == 7:
        return "bookSection"
    if tail % 17 == 11:
        return "document"
    return "journalArticle"


def _build_papers():
    papers = []
    for (key, cluster, title, authors, year, journal, doi, abstract,
         collections, tags) in _RAW:
        papers.append({
            "key": key,
            "title": title,
            "authors": list(authors),
            "abstract": abstract,
            "year": year,
            "date": f"{year}-06-01",
            "journal": journal,
            "volume": str(1 + (year - 2021) % 4),
            "issue": str(1 + (year + cluster) % 3),
            "doi": doi,
            "tags": list(tags),
            "collections": list(collections),
            "item_type": _demo_item_type(key, journal),
            "zotero_uri": f"zotero://select/library/items/{key}",
            "library": dict(_LIBRARY),
        })
    return papers


#: 条目 key -> 聚类 id。单独存放，使 DEMO_PAPERS 的字段与真实 schema 完全一致。
_CLUSTER_OF: dict[str, int] = {row[0]: row[1] for row in _RAW}


def _cluster_of(paper: dict) -> int:
    """推算一篇文献的演示聚类。"""
    key = str(paper.get("key") or "")
    if key in _CLUSTER_OF:
        return _CLUSTER_OF[key]
    # 兜底：按期刊名映射到最近的演示聚类。
    journal = str(paper.get("journal") or "")
    for name, index in enumerate(_CLUSTER_NAMES):
        if name and name in journal:
            return index
    return 0


#: 28 篇虚构文献，字段与 `zotero.normalize_paper()` 的输出一致。
DEMO_PAPERS: list[dict] = _build_papers()

#: 10 个虚构合集。parentCollection 为 None 或本列表中另一个合集的 key。
DEMO_COLLECTIONS: list[dict] = [
    {"key": key, "name": name, "parentCollection": parent, "library": dict(_LIBRARY)}
    for key, name, parent in _COLLECTION_ROWS
]

#: 少量用于"期刊动态"页面的假目录条目。
DEMO_TRANSLATIONS: dict = {
    "TR000001": {
        "external_id": "TR000001",
        "title": "口述史的媒介痕迹：访谈录音中的设备噪音作为叙事线索",
        "abstract": "本文讨论口述史录音中的设备噪音如何被访谈者与整理者共同塑造为叙事线索，"
                    "并给出一套标注噪音类型的示例词表。材料为演示用的合成片段。",
    },
    "TR000002": {
        "external_id": "TR000002",
        "title": "术语表粒度与长篇翻译成本：一个假想项目的成本结构",
        "abstract": "本文以虚构项目为前提，比较三种术语表粒度设定下译后编辑工时的变化，"
                    "并说明成本曲线在何种规模上开始变平。",
    },
    "TR000003": {
        "external_id": "TR000003",
        "title": "推荐反馈对长尾创作者风险判断的间接作用",
        "abstract": "本文从反馈闭环的角度讨论推荐机制如何间接塑造创作者对内容取舍的判断，"
                    "并用一个自拟的模拟环境说明机制方向。",
    },
    "TR000004": {
        "external_id": "TR000004",
        "title": "非线性叙事中因果链重建的最小推断单位",
        "abstract": "本文提出读者在顺序被打乱时重建因果链所需的最小推断单位，"
                    "并用一组自拟短篇结构说明该单位的粒度。",
    },
}


# ---------------------------------------------------------------------------
# 确定性伪随机工具
# ---------------------------------------------------------------------------

def _stable_unit(text: str) -> float:
    """把任意字符串映射到 [0, 1) 的确定性浮点数。"""
    digest = hashlib.sha256(str(text).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") / float(1 << 64)


def _stable_int(text: str, modulo: int) -> int:
    digest = hashlib.sha256(str(text).encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") % max(1, modulo)


# ---------------------------------------------------------------------------
# 假正文（英文段落）
# ---------------------------------------------------------------------------

_PAGE_TEMPLATES = (
    "This section develops the argument in three moves. First, the object under study is "
    "reframed as a set of relations rather than a fixed entity, which shifts what counts as "
    "evidence. Second, each relation is made explicit through a small number of working "
    "distinctions, and the distinctions are stated so that they can be applied by a reader "
    "who has not followed the argument from the beginning. Third, the limits of the framing "
    "are acknowledged, and a neighbouring framing is sketched to show where the present one "
    "would break down. The discussion below stays at the level of design: it reports what "
    "was done in the design, not an estimate of how large the effect is in the world.",
    "The methodological choice that most shapes the remainder of the discussion is the decision "
    "to treat annotation units as bounded objects. Once the unit is bounded, several otherwise "
    "awkward cases resolve into routine decisions, and the residual difficulty concentrates in "
    "one place that can be described rather than solved. Readers who adopt the framework should "
    "note that the boundaries are conventions, and that changing them changes the description. "
    "For that reason the author keeps a record of the earlier convention alongside the current "
    "one, so that the two can be compared rather than silently merged.",
    "Two objections deserve direct answers. The first concerns whether the distinctions drawn here "
    "are finer than the practice they describe; the author concedes that in several places they "
    "are, and argues that the excess precision is the price of making the practice discussable. "
    "The second objection concerns generalisation. Since the material examined in this study was "
    "assembled for illustrative purposes, the argument should be read as a proposal about how a "
    "study might be organised, not as a report about what is generally the case. What the "
    "material does support is a narrower claim: that the proposed organisation is workable, and "
    "that its working parts can be named.",
    "A closing note on terminology. Several terms in this field carry more than one sense, and "
    "the disambiguation adopted here follows the domain of use rather than the dictionary. Where "
    "an alternative convention is likely to be met in adjacent literature, the alternative is "
    "named in the notes so that the difference can be tracked. The aim is not to settle the "
    "terminology but to make the present description unambiguous enough that another group could "
    "repeat it and get comparable material. That repeatability is the only criterion applied "
    "here, and the author regards it as a modest but necessary one.",
)


def _fake_page_text(key: str, page: int) -> str:
    """为某条目生成一页稳定的假英文正文。"""
    index = (_stable_int(f"{key}:page", len(_PAGE_TEMPLATES)) + page) % len(_PAGE_TEMPLATES)
    body = _PAGE_TEMPLATES[index]
    header = (f"Section {page}. {body}")
    tail = (" This paragraph is part of a synthetic demonstration corpus and describes no "
            "empirical finding, sample, or published result of any kind.")
    return header + tail


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text or "")
    return [part.strip() for part in parts if len(part.strip()) >= 40]


# ---------------------------------------------------------------------------
# DemoGateway
# ---------------------------------------------------------------------------

class DemoGateway:
    """`ZoteroGateway` 的演示替身。

    所有读取方法返回合成数据；所有写入方法明确报错，避免演示模式意外改动
    真实 Zotero 库。
    """

    def indexed_keys(self) -> set:
        """The demo papers have vectors: the map projects them.

        Without this the capability check said none of them could be
        projected, while the map was drawing them — the demo contradicting
        itself.
        """
        return {paper["key"] for paper in DEMO_PAPERS}

    def __init__(self, *, library: dict | None = None):
        self.library = dict(library or _LIBRARY)
        self._by_key = {paper["key"]: paper for paper in DEMO_PAPERS}

    # -- 读取 ---------------------------------------------------------------
    def notes_of(self, item_key: str = None, limit: int = 100) -> list:
        """The synthetic notes.

        The demo's notes exist so that the report writeback can be
        demonstrated: the write goes to a list in memory, and reading it
        back shows the note the tool would have written.
        """
        notes = list(getattr(self, '_notes', []) or [])
        if item_key:
            notes = [note for note in notes if note.get('parentItem') == item_key]
        return notes[:int(limit)]

    def notes_with_tag(self, tag: str, limit: int = 500) -> list:
        """The synthetic notes carrying one tag."""
        wanted = str(tag or '').strip()
        out = []
        for note in self.notes_of(limit=limit):
            names = []
            for entry in (note.get('tags') or []):
                names.append(str(entry.get('tag') if isinstance(entry, dict) else entry))
            if wanted in names:
                out.append(note)
        return out

    def write_note(self, key: str, title: str, body: str, tags=None):
        """Write or update one synthetic note.

        The shape is the one the real gateway takes, so the code above
        this one cannot tell the difference.
        """
        from . import attach
        notes = list(getattr(self, '_notes', []) or [])
        marker = attach.MARKER % str(key)
        record = {
            'key': 'DEMONOTE%s' % str(len(notes) + 1).zfill(4),
            'title': str(title or '')[:120],
            'text': str(body or ''),
            'html': '<p>' + str(body or '').replace('\n', '</p><p>') + '</p>',
            'tags': [{'tag': str(tag)} for tag in (tags or [])],
            'parentItem': None,
            'marker': marker,
        }
        replaced = False
        for index, note in enumerate(notes):
            if note.get('marker') == marker:
                notes[index] = record
                replaced = True
                break
        if not replaced:
            notes.append(record)
        self._notes = notes
        return record

    def items(self, refresh: bool = False) -> list[dict]:
        return [copy.deepcopy(paper) for paper in DEMO_PAPERS]

    def collections(self, refresh: bool = False) -> list[dict]:
        return [copy.deepcopy(row) for row in DEMO_COLLECTIONS]

    def paper(self, key: str) -> dict:
        if not isinstance(key, str) or not re.fullmatch(r"[A-Z0-9]{8}", key):
            raise IntegrationError("无效的 Zotero 条目 key。", "invalid_key")
        record = self._by_key.get(key)
        if record is None:
            raise IntegrationError("演示文库中没有这个条目。", "not_found")
        result = copy.deepcopy(record)
        result["library"] = dict(self.library)
        return result

    def evidence(self, key: str, max_pages: int = 40, max_chars: int = 90000) -> dict:
        paper = self.paper(key)
        if not isinstance(max_pages, int) or max_pages < 1 or not isinstance(max_chars, int) or max_chars < 1:
            raise IntegrationError("全文读取上限无效。")
        page_count = 2 + (_stable_int(f"{key}:pages", 2))  # 2 或 3 页
        page_count = min(page_count, max_pages)
        pages, used = [], 0
        for number in range(1, page_count + 1):
            body = _fake_page_text(key, number)
            available = max_chars - used
            if available <= 0:
                break
            if len(body) > available:
                body = body[:available]
            pages.append({"page": number, "text": body, "label": f"PDF 物理页 {number}"})
            used += len(body)
        warnings = ["页码为 PDF 物理页（从 1 起）；印刷页码未知。",
                    "演示模式：正文为合成占位文本，不含任何真实文献内容。"]
        coverage = "fulltext" if len(pages) == page_count and used < max_chars else "partial"
        result = {"key": key, "coverage": coverage, "pages": pages,
                  "abstract": paper["abstract"], "total_pages": page_count,
                  "warnings": warnings}
        result["fingerprint"] = hashlib.sha256(json.dumps(
            {"library": self.library, "evidence": result}, ensure_ascii=False,
            sort_keys=True).encode("utf-8")).hexdigest()
        return result

    def semantic(self, query: str = "", seed_key: str = "", min_distance: float = 0.0,
                 max_distance: float = 2.0, limit: int = 100,
                 allowed_keys: list | None = None) -> dict:
        if not isinstance(query, str) or len(query) > 20000:
            raise IntegrationError("语义查询无效或过长。")
        if bool(query.strip()) == bool(seed_key):
            raise IntegrationError("语义检索需要主题或种子条目其中一项。")
        library_keys = {paper["key"] for paper in DEMO_PAPERS}
        if seed_key and seed_key not in library_keys:
            raise IntegrationError("种子条目不在当前文库。")
        allowed = library_keys if allowed_keys is None else {str(k) for k in allowed_keys}
        if seed_key and seed_key not in allowed:
            allowed.add(seed_key)
        if allowed - library_keys:
            raise IntegrationError("候选 key 不在当前文库，已拒绝跨库混用。", "library_mismatch")
        anchor = seed_key or query.strip()
        scored = []
        for key in sorted(allowed):
            salt = f"{anchor}|{key}"
            distance = 0.05 + 0.90 * _stable_unit(salt)
            if min_distance <= distance <= max_distance:
                scored.append({"key": key, "distance": round(distance, 6)})
        scored.sort(key=lambda row: (row["distance"], row["key"]))
        total = len(scored)
        selected = scored[:max(1, min(int(limit), total))] if total else []
        index_chunks = 3 * len(DEMO_PAPERS)
        return {
            "items": selected,
            "indexed_items": len(DEMO_PAPERS),
            "total_candidates": total,
            "index_total_items": len(DEMO_PAPERS),
            "index_chunks": index_chunks,
            "coverage": "fulltext",
            "warnings": ["演示模式：距离由条目 key 的哈希确定性生成，不反映真实语义相似度。"],
            "metric": "cosine_distance",
            "full_candidate_scan": True,
            "query_source": "demo_synthetic",
        }

    def semantic_tails(self, query: str, tail: int = 5, allowed_keys: list | None = None,
                       limit: int = 1000, seed_key: str = '') -> dict:
        """Both ends of the distance ordering, for the demo library.

        Without this the "similar and dissimilar" draw fails in demo mode,
        which is the mode a first-time user actually sees. The distances are
        the same deterministic hash the demo's other semantic search uses, so
        they are reproducible and clearly labelled as synthetic.
        """
        seed_key = str(seed_key or "")
        if seed_key:
            pass  # the reference is the paper, so a query is not required
        elif not isinstance(query, str) or not query.strip() or len(query) > 20000:
            raise IntegrationError("请先写下一个想法或词组。")
        library_keys = {paper["key"] for paper in DEMO_PAPERS}
        allowed = library_keys if allowed_keys is None else {str(k) for k in allowed_keys}
        if allowed - library_keys:
            raise IntegrationError("候选 key 不在当前文库，已拒绝跨库混用。", "library_mismatch")
        # The reference is the seed when there is one, and the seed is not
        # a neighbour of itself.
        anchor = seed_key or query.strip()
        scored = []
        for key in sorted(allowed):
            if seed_key and key == seed_key:
                continue
            distance = 0.05 + 0.90 * _stable_unit(f"{anchor}|{key}")
            scored.append({"key": key, "distance": round(distance, 6)})
        scored.sort(key=lambda row: (row["distance"], row["key"]))
        if not scored:
            raise IntegrationError("当前范围内没有可比较的文献。")
        size = int(max(1, min(int(tail), max(1, len(scored)))))
        return {
            "items": scored[:max(1, min(int(limit), len(scored)))],
            "similar_tail": scored[:size],
            "dissimilar_tail": list(reversed(scored[-size:])),
            "scored_items": len(scored),
            "matched_items": len(scored),
            "closest_distance": round(float(scored[0]["distance"]), 6) if scored else None,
            "farthest_distance": round(float(scored[-1]["distance"]), 6) if scored else None,
            "tail_size": size,
            "query_source": "demo_synthetic",
            "vector_source": "demo_synthetic",
            "aggregation": "cosine_distance_to_item_mean_vector",
            "full_candidate_scan": True,
            "warnings": ["演示模式：距离由条目 key 的哈希确定性生成，不反映真实语义相似度。"],
        }

    def status(self) -> dict:
        return {
            "available": True,
            "library": dict(self.library),
            "total_items": len(DEMO_PAPERS),
            "total_collections": len(DEMO_COLLECTIONS),
            "complete": True,
            "warnings": ["演示模式：使用合成假数据，不读取真实 Zotero 库。"],
            "semantic": {"available": True, "indexed_items": len(DEMO_PAPERS),
                         "index_chunks": 3 * len(DEMO_PAPERS),
                         "metric": "cosine_distance",
                         "source": "demo_synthetic"},
        }

    def find_by_doi(self, doi: str) -> list[dict]:
        if not isinstance(doi, str) or not doi.strip():
            raise IntegrationError("DOI 无效。")
        target = doi.strip().lower()
        return [copy.deepcopy(paper) for paper in DEMO_PAPERS
                if str(paper.get("doi") or "").strip().lower() == target]

    # -- 写入（一律拒绝） ---------------------------------------------------
    def import_doi(self, doi: str):
        raise IntegrationError("演示模式不支持写入 Zotero。")

    def add_tags(self, key: str, tags: list) -> list:
        raise IntegrationError("演示模式不支持写入 Zotero。")

    def ensure_collection(self, name: str, parent_key: str | None = None):
        raise IntegrationError("演示模式不支持写入 Zotero。")

    def collection_contains(self, key: str, collection_key: str) -> bool:
        paper = self.paper(key)
        return collection_key in (paper.get("collections") or [])

    def add_to_collection(self, key: str, collection_key: str):
        raise IntegrationError("演示模式不支持写入 Zotero。")

    def has_child_note(self, key: str, marker: str) -> bool:
        return False

    def child_note_texts(self, key: str) -> list:
        return []

    def add_child_note(self, key: str, markdown: str):
        raise IntegrationError("演示模式不支持写入 Zotero。")

    def set_extra(self, key: str, extra: str):
        raise IntegrationError("演示模式不支持写入 Zotero。")

    def get_extra(self, key: str) -> str:
        return ""


# ---------------------------------------------------------------------------
# 演示用向量空间布局
# ---------------------------------------------------------------------------

_MAP_SEED = 20261204


def demo_map(gateway_items: list[dict]) -> dict:
    """生成与 `map_routes.merge_map()` 完全同形状的演示投影结果。

    坐标是确定性的：每个主题聚类落在一个固定种子生成的中心附近，组内做小幅
    抖动，整体归一化到 [-1, 1]，因此散点图上能看出明显的团簇结构。
    """
    items = [paper for paper in (gateway_items or []) if isinstance(paper, dict)]
    if not items:
        raise IntegrationError("演示文库为空，无法生成投影。", "empty_library")

    by_cluster: dict[int, list[dict]] = {}
    for paper in items:
        cluster = _cluster_of(paper)
        by_cluster.setdefault(cluster, []).append(paper)

    rng = random.Random(_MAP_SEED)
    cluster_ids = sorted(by_cluster)
    centers = {}
    angle_step = 2 * math.pi / max(1, len(cluster_ids))
    for index, cluster in enumerate(cluster_ids):
        angle = angle_step * index + 0.35
        radius = 0.62 + 0.12 * rng.random()
        centers[cluster] = (radius * math.cos(angle), radius * math.sin(angle))

    points, cluster_titles = [], {}
    for cluster in cluster_ids:
        center_x, center_y = centers[cluster]
        for paper in sorted(by_cluster[cluster], key=lambda row: str(row.get("key"))):
            key = str(paper.get("key"))
            offset_x = rng.gauss(0.0, 0.11)
            offset_y = rng.gauss(0.0, 0.11)
            points.append({
                "key": key,
                "x": round(center_x + offset_x, 6),
                "y": round(center_y + offset_y, 6),
                "cluster": cluster,
                "title": str(paper.get("title") or ""),
                "year": paper.get("year"),
                "journal": str(paper.get("journal") or ""),
                "authors": [str(a) for a in (paper.get("authors") or [])],
                "collections": [str(c) for c in (paper.get("collections") or [])],
            })
            cluster_titles.setdefault(cluster, []).append(paper.get("title"))

    scale = max((abs(point["x"]) for point in points), default=0.0)
    scale = max(scale, max((abs(point["y"]) for point in points), default=0.0))
    if scale > 0:
        for point in points:
            point["x"] = round(point["x"] / scale, 6)
            point["y"] = round(point["y"] / scale, 6)

    points.sort(key=lambda row: row["key"])
    clusters = []
    for cluster in cluster_ids:
        titles = sorted({str(t) for t in cluster_titles.get(cluster, []) if t})
        clusters.append({"id": cluster, "size": len(titles), "sample_titles": titles[:3]})
    clusters.sort(key=lambda row: (-row["size"], row["id"]))

    explained = [0.14, 0.11]
    stats = {
        "items": len(points),
        "clusters": len(clusters),
        "explained": explained,
        "explained_total": round(sum(explained), 6),
        "k": len(clusters),
        "method": "demo_synthetic_mds",
        "index_chunks": 3 * len(items),
        "index_items": len(items),
        "library_total": len(items),
        "mapped": len(points),
        "missing": 0,
        "seed": _MAP_SEED,
        "seconds": 0.0,
        "dimensions": 2,
        "index_total": 3 * len(items),
        "missing_from_index": 0,
        "unknown_group_rows": 0,
        "foreign_group_rows": 0,
        "warnings": ["演示模式：坐标由固定种子合成，不代表真实语义距离。"],
    }
    warnings = list(stats["warnings"])
    return {"points": points, "stats": stats, "clusters": clusters, "warnings": warnings}


def demo_map_runner(config_path, payload):
    """`map_routes.register(..., runner=...)` 所需的 runner 签名。

    真实 runner 只负责把向量读出来（keys + base64 float32 + spreads），
    投影与聚类由应用进程里的 map_projection 完成。这个函数按同样的形状返回，
    于是演示模式与真实模式走完全相同的下游代码路径。
    """
    import base64

    import numpy as np

    gateway = DemoGateway()
    papers = gateway.items()
    keys = [str(p["key"]) for p in papers]
    count = max(1, len(keys))
    dims = 96
    rng = np.random.default_rng(20261204)
    # Deterministic, loosely clustered vectors so the projection has structure.
    centres = rng.normal(size=(7, dims))
    labels = [_cluster_of(p) for p in papers]
    vectors = np.asarray([
        centres[label] + rng.normal(scale=0.35, size=dims) for label in labels
    ], dtype=np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    spreads = np.asarray([0.15 + 0.05 * (i % 5) for i in range(count)], dtype=np.float32)

    def encode(array):
        return base64.b64encode(np.ascontiguousarray(array, dtype=np.float32).tobytes()).decode("ascii")

    return {
        "keys": keys,
        "vectors": encode(vectors),
        "spreads": encode(spreads.reshape(-1, 1)),
        "dimensions": dims,
        "stats": {"chunks": count * 4, "index_total": count * 4, "index_items": count,
                  "unknown_group_rows": 0, "foreign_group_rows": 0, "missing_from_index": 0,
                  "dimensions": dims, "seconds": 0.01},
        "warnings": ["演示模式：向量由固定种子合成，不代表真实语义距离。"],
    }


# ---------------------------------------------------------------------------
# DemoAnalyzer
# ---------------------------------------------------------------------------

_MODEL = "demo-offline"
_PROVIDER = "demo"

#: 演示分析使用的维度（取自 analysis.PAPER_HEADINGS 的前几个）。
_ANALYZE_HEADINGS = ("核心问题", "理论概念", "方法操作化", "隐含假设", "局限")


def _demo_usage(requests: int = 1) -> dict:
    return {"requests": requests, "input_tokens": 0, "output_tokens": 0, "total_tokens": 0}


def _demo_audit(requests: int = 1) -> dict:
    return {
        "provider": _PROVIDER,
        "model": _MODEL,
        "base_url": "",
        "usage": _demo_usage(requests),
        "requests": [{"stage": "demo", "attempt": 1, "sent": False,
                      "note": "演示模式未发出任何网络请求。"}] * requests,
    }


class DemoAnalyzer:
    """`analysis.Analyzer` 的演示替身：产出形状一致、内容全为虚构。"""

    def __init__(self, *args, **kwargs):
        self._args = args
        self._kwargs = kwargs

    # -- 状态 ---------------------------------------------------------------
    def status(self) -> dict:
        return {"ready": True, "provider": _PROVIDER, "model": _MODEL, "base_url": ""}

    # -- 通用 JSON 问答（Bridge Lab 的两问）--------------------------------
    def call_json(self, task, data, *, stage="generic", max_tokens=4000,
                  reasoning="off") -> dict:
        """Answer a general question with synthetic content.

        The two questions the Bridge Lab asks are answered here: what
        might connect this material, and what would break the connection.
        The quotes are taken from the material that was given, so the
        evidence rule applies to the demo as it does to the real thing.
        """
        material = data.get("material") if isinstance(data, dict) else None
        if not isinstance(material, list) or not material:
            material = data.get("source") if isinstance(data, dict) else None
        if not isinstance(material, list):
            material = []
        texts = []
        for item in material:
            if isinstance(item, dict):
                body = str(item.get("text") or item.get("excerpt") or item.get("title") or "")
            else:
                # The explore prompt carries the two sides as lists of
                # titles, not as records — so a plain string is a title
                # and it is what the demo has to work with.
                body = str(item)
            if body.strip():
                texts.append(body)
        # The whole material, not the truncated version: a quotation that
        # was cut in the middle of a sentence is not in the text as it
        # stands, and the evidence rule would rightly refuse it.
        blob = "\n".join(texts)
        quote_source = blob

        def quote():
            """A sentence from the material, so the demo's quotes check out.

            The page markers are not part of the text, so they are stripped
            first — a quotation that is a label is not a quotation.
            """
            cleaned = quote_source
            for marker in ("[第 PDF 物理页 ", " 页]", "[第 ", " 页]"):
                cleaned = cleaned.replace(marker, " ")
            for part in cleaned.replace("\n", "。").split("。"):
                part = part.strip()
                if len(part) >= 12 and not part.startswith("["):
                    # As it is: adding a full stop that is not in the
                    # text would make the quotation unquotable.
                    return part
            return ""

        # Which question this is. The prompt says so in its data, because
        # three questions share this one call and the wording is not a
        # reliable signal.
        kind = data.get("question_kind") if isinstance(data, dict) else None
        if kind == "challenge":
            found = quote()
            findings = [{
                "kind": "boundary",
                "title": "演示：一条适用边界",
                "detail": "这是演示模式生成的边界，不是真实的文献判断。",
                "quotes": [found] if found else [],
                "boundary": "演示数据",
                "source_refs": [str(item.get("key") or "") for item in material
                                if isinstance(item, dict)][:4],
            }]
            return {"findings": findings, "outcome": "narrowed",
                    "summary": "演示模式：这是一次模拟的检验，没有真实结论。"}
        if kind == "followup":
            # One question about one suggestion. The answer is kept, and it
            # says whether it could be shown against the material.
            found = quote()
            return {
                "answer": ("演示模式：这是对这条联系的一次模拟回答，没有真实结论。"
                           + ("材料里能找到这样一句话：" + found if found else "")),
                "quotes": [found] if found else [],
            }
        suggestions = []
        for index, item in enumerate(material[:3]):
            if isinstance(item, dict):
                title = str(item.get("title") or item.get("text") or "一篇文献")[:40]
                key = str(item.get("key") or "")
            else:
                # A title, not a record.
                title = str(item)[:40]
                key = ""
            suggestions.append({
                "kind": ["structural_similarity", "mechanism_transfer",
                         "method_transfer"][index % 3],
                "title": "演示：%s 与另一侧的可能联系" % title,
                "detail": "这是演示模式生成的联系，不对应任何真实文献。",
                "evidence_status": "analogy",
                "transformation": "concept_substituted",
                "verdict": "functional_analogy",
                "quotes": [],
                "source_refs": [key] if key else [],
                "target_refs": [],
            })
        return {"suggestions": suggestions,
                "note": "演示模式：这些联系是合成的，不对应任何真实文献。"}

    # -- 单篇分析 -----------------------------------------------------------
    def analyze(self, paper: dict, evidence: dict, question: str = "",
                related: list | None = None) -> dict:
        if not isinstance(paper, dict) or not isinstance(evidence, dict):
            raise IntegrationError("paper 和 evidence 必须是对象。")
        key = paper.get("key")
        if not isinstance(key, str) or not key or evidence.get("key", key) != key:
            raise IntegrationError("论文与证据的来源 key 不一致或缺失。")
        pages = [page for page in (evidence.get("pages") or [])
                 if isinstance(page, dict) and str(page.get("text") or "").strip()]
        warnings = [str(w) for w in (evidence.get("warnings") or []) if str(w).strip()]
        warnings.append("演示模式：以下论断由合成文本生成，不对应任何真实文献。")

        # 从假正文里取逐字短引文，保证引文确实出现在给定的证据里。
        quotes = []
        for page in pages:
            for sentence in _sentences(str(page.get("text") or "")):
                if len(sentence) > 480:
                    sentence = sentence[:480].rsplit(" ", 1)[0] + "."
                quotes.append({"key": key, "page": int(page.get("page") or 1),
                               "quote": sentence, "source": "pdf", "verified": True})
        abstract = str(evidence.get("abstract") or paper.get("abstract") or "")
        if abstract:
            quotes.append({"key": key, "page": None, "quote": abstract[:300],
                           "source": "abstract", "verified": True})

        headings = list(_ANALYZE_HEADINGS[:4])
        sections = []
        for index, heading in enumerate(headings):
            claims = []
            for offset in (index, index + 1):
                if offset < len(quotes):
                    claims.append({
                        "text": f"{heading}（演示性归纳）：该维度在本文中的处理方式如上引片段所示，"
                                f"此处不构成对真实研究的判断。",
                        "kind": "source" if offset == index else "inference",
                        "evidence": [quotes[offset]],
                    })
            if not claims:
                claims.append({"text": "现有资料不足，尚无可验证的结论。",
                               "kind": "uncertain", "evidence": []})
            sections.append({"heading": heading, "claims": claims})

        audit = _demo_audit(1)
        return {
            "title": str(paper.get("title") or key),
            "kind": "paper",
            "sections": sections,
            "coverage": str(evidence.get("coverage") or ("partial" if pages else "abstract")),
            "warnings": list(dict.fromkeys(warnings)),
            "model": _MODEL,
            "provider": _PROVIDER,
            "usage": audit["usage"],
            "source_keys": [key],
            "question": question,
            "audit": audit,
            "fingerprint": evidence.get("fingerprint"),
            "verification": "normalized_whitespace_exact_substring",
        }

    # -- 批量比较 -----------------------------------------------------------
    def synthesize(self, cards: list[dict], question: str = "") -> dict:
        if not isinstance(cards, list) or not 1 <= len(cards) <= 30:
            raise IntegrationError("批量综合需要1至30篇已分析卡片。")
        if any(card.get("kind") != "paper" for card in cards if isinstance(card, dict)):
            raise IntegrationError("综合输入必须是逐篇分析完成的 paper 卡片。")

        source_keys = list(dict.fromkeys(str(key) for card in cards
                                          for key in card.get("source_keys", [])))
        # 动态维度：按卡片数量与主题线索生成，不使用固定四维。
        dimension_pool = ("研究对象与证据层级", "概念界定的可迁移性",
                           "方法操作化的可复核程度", "解释强度与外推边界",
                           "隐含前提的共享程度", "学术共同体中的位置")
        count = max(2, min(3, len(cards)))
        dimensions = []
        for index in range(count):
            name = dimension_pool[(index + len(cards)) % len(dimension_pool)]
            dimensions.append({
                "name": name,
                "definition": f"该维度比较这批文献在「{name}」上的取值差异；演示模式下的取值均为合成文本。",
                "output_format": "一句陈述",
                "tension": "无明显张力（演示数据）",
            })

        claims_pool = []
        for card in cards:
            for section in card.get("sections", []):
                for claim in section.get("claims", []):
                    if claim.get("evidence"):
                        claims_pool.append(claim)
        cells, contrasts = [], []
        for index, dimension in enumerate(dimensions):
            for card in cards:
                key = str((card.get("source_keys") or [""])[0])
                evidence = []
                if claims_pool:
                    evidence = [claims_pool[(index + len(cells)) % len(claims_pool)]
                                .get("evidence", [])[:1]]
                cells.append({"key": key, "dimension": dimension["name"],
                              "value": "演示性取值：用于渲染比较矩阵。",
                              # The six-value vocabulary, so the demo exercises
                              # the same branch as a real run. `no_evidence`
                              # here would be a record that never said which
                              # kind of emptiness it meant.
                              "status": "present" if evidence else "source_incomplete",
                              "evidence": evidence})
            pairs = [[str((card.get("source_keys") or [""])[0]) for card in cards[:2]]]
            contrasts.append({
                "dimension": dimension["name"],
                "text": "（演示性对照）两篇文献在该维度上的差异由合成数据生成，不代表真实结论。",
                "pairs": pairs,
                "evidence": [],
                "confidence": "low",
                "downgrades": ["演示数据，无真实证据支持。"],
                "ref": f"dim{index + 1}#1",
                "verdict": {"type": "insufficient_evidence", "why": "演示模式没有真实证据。",
                            "strength": 0, "needs": "无"},
            })

        sections = []
        for dimension in dimensions:
            claims = []
            for contrast in [c for c in contrasts if c["dimension"] == dimension["name"]]:
                claims.append({"text": contrast["text"], "kind": "inference",
                               "evidence": contrast["evidence"],
                               "confidence": contrast["confidence"],
                               "pairs": contrast["pairs"]})
            if not claims:
                claims = [{"text": "现有资料不足，尚无可验证的结论。", "kind": "uncertain",
                           "evidence": []}]
            sections.append({"heading": dimension["name"], "claims": claims})

        warnings = ["演示模式：横向比较基于合成卡片，不构成任何真实文献结论。"]
        conflicts = {kind: [] for kind in ("real_conflict", "scale_mismatch",
                                          "concept_mismatch", "complementary",
                                          "insufficient_evidence")}
        for contrast in contrasts:
            kind = (contrast.get("verdict") or {}).get("type") or "insufficient_evidence"
            conflicts.setdefault(kind, []).append({
                "text": contrast["text"], "pairs": contrast["pairs"], "strength": 0})
        audit = _demo_audit(2)
        return {
            "title": "多文献横向比较",
            "kind": "batch",
            "sections": sections,
            "coverage": "mixed",
            "cards": copy.deepcopy(cards),
            "source_keys": source_keys,
            "dimensions": [dimension["name"] for dimension in dimensions],
            "matrix": {"dimensions": dimensions, "cells": cells},
            "conflicts": conflicts,
            "warnings": warnings,
            "question": question,
            "model": _MODEL,
            "provider": _PROVIDER,
            "usage": audit["usage"],
            "audit": audit,
            "verification": "input_card_citation_allowlist_min_pairs_2",
        }

    # -- 翻译 ---------------------------------------------------------------
    def translate(self, items: list[dict], target_language: str = "简体中文") -> dict:
        if not isinstance(items, list) or not items:
            raise IntegrationError("没有需要翻译的条目。")
        results = []
        for item in items:
            if not isinstance(item, dict):
                continue
            external_id = str(item.get("external_id") or "")[:120]
            title = str(item.get("title") or "")[:2000]
            abstract = str(item.get("abstract") or "")[:4000]
            if not external_id or not (title or abstract):
                continue
            results.append({
                "external_id": external_id,
                "title": f"（演示译文）{title}",
                "abstract": f"（演示译文）{abstract}",
                "status": "translated",
                "has_abstract": bool(abstract),
            })
        audit = _demo_audit(1)
        return {
            "kind": "translation",
            "target_language": target_language,
            "items": results,
            "warnings": ["演示模式：译文为占位标记，不含真实翻译结果。"],
            "model": _MODEL,
            "provider": _PROVIDER,
            "usage": audit["usage"],
            "audit": audit,
        }

    # -- 期刊目录筛选 -------------------------------------------------------
    def screen(self, items: list[dict], question: str = "", max_picks: int = 8) -> dict:
        if not isinstance(items, list) or not items:
            raise IntegrationError("没有可筛选的目录条目。")
        prepared = [item for item in items
                    if isinstance(item, dict) and str(item.get("external_id") or "").strip()]
        if not prepared:
            raise IntegrationError("没有可筛选的目录条目。")
        max_picks = max(1, min(int(max_picks or 8), len(prepared)))
        picks = []
        for rank, item in enumerate(prepared[:max_picks], 1):
            external_id = str(item.get("external_id"))
            title = str(item.get("title") or "")
            has_abstract = bool(item.get("abstract"))
            picks.append({
                "external_id": external_id,
                "rank": rank,
                "fit": f"（演示性判断）{title} 与提问的关联为合成文本生成。",
                "caution": "演示模式没有真实内容，判断仅为占位。"
                           if has_abstract else
                           "该条目没有摘要，演示模式下判断依据更弱。",
                "has_abstract": has_abstract,
            })
        audit = _demo_audit(1)
        return {
            "kind": "screen",
            "question": question,
            "dimensions": ["与提问的直接相关性（演示）", "证据可用度（演示）", "新颖性印象（演示）"],
            "picks": picks,
            "reviewed": len(prepared),
            "rejected_note": "（演示性说明）其余条目在演示模式下未作判断。",
            "warnings": ["演示模式：筛选结果为合成占位，不构成真实推荐。"],
            "model": _MODEL,
            "provider": _PROVIDER,
            "usage": audit["usage"],
            "audit": audit,
        }

    # -- 期刊分组 -----------------------------------------------------------
    def group_venues(self, names: list[str], instruction: str = "") -> dict:
        cleaned = [str(name).strip() for name in (names or []) if str(name).strip()][:200]
        if not cleaned:
            raise IntegrationError("没有可归类的期刊名称。")
        groups, used = [], set()
        for name in cleaned:
            if name in used:
                continue
            used.add(name)
            groups.append({
                "label": f"演示分组：{name}",
                "rationale": "演示模式下按名称逐一成组，不做真实刊源判断。",
                "members": [name],
            })
        audit = _demo_audit(1)
        return {
            "groups": groups,
            "ungrouped": [name for name in cleaned if name not in used],
            "warnings": ["演示模式：分组由模型提出，需要人工确认后才用于筛选；模型可能误并同名不同刊。"],
            "model": _MODEL,
            "usage": audit["usage"],
            "audit": audit,
        }
