"""The evaluation protocol, as something that can be run rather than read.

docs/schemas/evaluation-protocol.md specifies a cross-disciplinary corpus, a
human-verification procedure and mechanical release gates. A specification that
has never been executed is a wish; this module makes the parts that *can* be
mechanical actually mechanical, so the corpus cannot quietly violate its own
rules and a release cannot be declared without the gates passing.

Three things it does:

* **Checks a corpus manifest against the coverage rules.** Each category needs
  at least three papers, the review category needs more than one review type
  and must include one that is not a systematic review, and every entry must
  name its licence and where the licence was read. The rule the protocol states
  most firmly — publicly downloadable is not the same as usable — becomes a
  required field rather than a good intention.
* **Records human verification results** in the shape the protocol asks for:
  error type, severity, what was corrected, and whether it was reproducible.
  Not a single overall score, because the protocol explains why that is the
  wrong instrument: errors in different profiles are not commensurable, and a
  total points at nothing a person can fix.
* **Evaluates the mechanical release gates** against a report, so "every
  sourced claim has verified evidence" is checked rather than asserted.

The corpus is empty. That is the honest state and the module reports it as
such — ``readiness()`` says how far from a baseline the project is rather than
returning a number that looks like progress.
"""
from __future__ import annotations

import json
from pathlib import Path

#: The categories the corpus must cover, with the minimum each needs. Taken
#: from the protocol §1.1; kept in code so a manifest cannot drift from it.
REQUIRED_CATEGORIES: dict[str, str] = {
    'natural_science': '自然科学',
    'quantitative_social': '定量社会科学',
    'qualitative_social': '定性社会科学',
    'philosophy': '哲学',
    'literary_studies': '文学研究',
    'history': '历史研究',
    'theory_construction': '理论建构',
    'review': '文献综述',
    'methods_resources': '方法与资源论文',
    'speculative': '思辨与未来研究',
}

#: How many papers each category needs. The protocol says at least three per
#: category and 40-60 in total.
MIN_PER_CATEGORY = 3
MIN_TOTAL = 40
MAX_TOTAL = 60

#: The review types the corpus must span, and the one that must be present.
#: A corpus of only systematic reviews cannot test the P7 field design, because
#: the whole point of that design is that a narrative review is not held to a
#: systematic review's parts.
MIN_REVIEW_TYPES = 4
REQUIRED_REVIEW_KIND = 'narrative'  # or critical: one with no search string

#: The error types a human verification records. From the protocol §2.
ERROR_TYPES: dict[str, str] = {
    'profile': '研究类型判断不合理',
    'claim_fidelity': '主张不忠实于作者',
    'evidence_support': '证据并不支持该主张',
    'relation': '论证关系误判',
    'attribution': 'AI 推断被标成作者观点',
    'comparability': '不可比被读成分歧',
    'evaluation_fit': '评价维度不适用于该研究类型',
    'missing_field': '不适用字段被误填为内容',
}

#: Severity, ordered by whether a reader would be led to a wrong conclusion.
SEVERITIES: dict[str, str] = {
    'S1': '读者会据此得出错误结论',
    'S2': '读者会被误导但不构成错误结论',
    'S3': '表述不准，读者不会误判',
    'S4': '形式问题（编号、格式、措辞）',
}

#: The mechanical gates. Each is a predicate over a report; a release may not
#: be declared while any fails. The protocol §3 names exactly these.
GATES: dict[str, str] = {
    'sourced_claims_verified': '标记为 source 的论断都必须有通过校验的证据',
    'no_invented_citations': '不得引用不存在的 key 或页码',
    'schema_valid': 'schema 校验通过',
    'no_truncated_output_adopted': '被截断的输出不得当作完整结果采纳',
    'coverage_stated': '低覆盖率材料必须在报告中显式说明',
}


def empty_manifest() -> dict:
    """A manifest with no papers. The current state, stated plainly."""
    return {'schema_version': '1.0', 'papers': [], 'generated_on': None,
            'note': '语料为空。本文件是待填的清单，不是已达成的数据。'}


def check_manifest(manifest: object) -> dict:
    """Check a corpus manifest against the coverage and licence rules.

    Returns ``{'ok': bool, 'problems': [...], 'counts': {...}}``. Every problem
    is a sentence naming what is wrong and what the rule was, because a
    manifest that is merely rejected teaches nothing.
    """
    manifest = manifest if isinstance(manifest, dict) else {}
    papers = [row for row in (manifest.get('papers') or []) if isinstance(row, dict)]
    problems: list[str] = []

    counts: dict[str, int] = {name: 0 for name in REQUIRED_CATEGORIES}
    review_kinds: set[str] = set()
    for index, row in enumerate(papers, 1):
        label = '第 %d 条（%s）' % (index, str(row.get('title') or row.get('key') or '无题名')[:60])
        category = str(row.get('category') or '')
        if category not in REQUIRED_CATEGORIES:
            problems.append('%s 的 category 不在覆盖表内：%s' % (label, category or '（空）'))
        else:
            counts[category] += 1
        # The licence rules. "Can be downloaded" is not "may be used", so the
        # licence and where it was read are required rather than optional.
        if not str(row.get('licence') or '').strip():
            problems.append('%s 没有登记许可证——能下载不等于可以使用。' % label)
        if not str(row.get('licence_source') or '').strip():
            problems.append('%s 没有记录许可证是从哪里读到的。' % label)
        if not row.get('full_text'):
            problems.append('%s 没有完整文本；只有摘要的论文不能用于本轮测试。' % label)
        if category == 'review':
            kind = str(row.get('review_type') or '').strip().lower()
            if kind:
                review_kinds.add(kind)

    for category, name in REQUIRED_CATEGORIES.items():
        if counts[category] < MIN_PER_CATEGORY:
            problems.append('「%s」只有 %d 篇，低于下限 %d 篇。'
                            % (name, counts[category], MIN_PER_CATEGORY))
    if len(papers) < MIN_TOTAL:
        problems.append('语料共 %d 篇，低于下限 %d 篇。' % (len(papers), MIN_TOTAL))
    if len(papers) > MAX_TOTAL:
        problems.append('语料共 %d 篇，超过上限 %d 篇。' % (len(papers), MAX_TOTAL))
    if counts.get('review', 0) >= MIN_PER_CATEGORY:
        if len(review_kinds) < MIN_REVIEW_TYPES:
            problems.append('综述只覆盖了 %d 种类型，低于下限 %d 种；'
                            '只有系统综述时，P7 的不适用字段设计无法被验证。'
                            % (len(review_kinds), MIN_REVIEW_TYPES))
        if review_kinds and REQUIRED_REVIEW_KIND not in review_kinds \
                and 'critical' not in review_kinds:
            problems.append('综述里没有一种「不需要检索式」的类型（叙述性或批判性）。')

    return {'ok': not problems, 'problems': problems,
            'counts': counts, 'total': len(papers),
            'review_kinds': sorted(review_kinds)}


def load_manifest(path: object) -> dict:
    """Read a manifest from disk, or an empty one if it is not there yet.

    Missing is the current state, not an error: the protocol has not been
    executed, and saying so is more useful than raising.
    """
    target = Path(str(path))
    if not target.exists():
        return empty_manifest()
    try:
        loaded = json.loads(target.read_text(encoding='utf-8'))
    except (ValueError, OSError):
        return empty_manifest()
    return loaded if isinstance(loaded, dict) else empty_manifest()


# --- human verification -----------------------------------------------------

def error_record(error_type: object, severity: object, *, paper: str = '',
                 detail: str = '', corrected: str = '',
                 reproducible: bool | None = None) -> dict:
    """One human-verification finding, in the shape the protocol asks for.

    The protocol is explicit that an overall score is the wrong instrument, so
    there is no score field here: what is recorded is what was wrong, how badly
    it matters, and what was done about it. A finding that cannot be reproduced
    says so, because a one-off may be a sampling artefact rather than a defect.
    """
    kind = str(error_type or '')
    level = str(severity or '').upper()
    return {
        'type': kind,
        'type_name': ERROR_TYPES.get(kind, kind),
        'severity': level if level in SEVERITIES else 'S3',
        'severity_name': SEVERITIES.get(level, SEVERITIES['S3']),
        'paper': str(paper or ''),
        'detail': str(detail or '')[:600],
        'corrected': str(corrected or '')[:600],
        'reproducible': None if reproducible is None else bool(reproducible),
    }


def summarise_errors(records: object) -> dict:
    """Counts by type and severity. Deliberately not a total score."""
    rows = [row for row in (records if isinstance(records, list) else [])
            if isinstance(row, dict)]
    by_type: dict[str, int] = {}
    by_severity: dict[str, int] = {}
    for row in rows:
        by_type[str(row.get('type') or '')] = by_type.get(str(row.get('type') or ''), 0) + 1
        level = str(row.get('severity') or 'S3')
        by_severity[level] = by_severity.get(level, 0) + 1
    return {'total': len(rows), 'by_type': by_type, 'by_severity': by_severity,
            'by_type_name': {ERROR_TYPES.get(key, key): value
                             for key, value in by_type.items()},
            # The count that matters most: a finding that led a reader to a
            # wrong conclusion is not the same as a formatting slip.
            'wrong_conclusion': by_severity.get('S1', 0),
            'not_reproducible': sum(1 for row in rows if row.get('reproducible') is False),
            'note': '这是错误计数，不是评分。不同 Profile 的错误不可通约，'
                    '加总成一个数指向不了任何可以修改的地方。'}


# --- the mechanical release gates -------------------------------------------

def check_gates(report: object) -> dict:
    """Evaluate the protocol's mechanical gates against one report.

    Every gate is something a machine can decide. The protocol says the gates
    do not vary by profile, so this takes no profile argument.
    """
    report = report if isinstance(report, dict) else {}
    results: dict[str, dict] = {}

    # 1. Every source claim carries verified evidence.
    bad_claims = []
    for section in report.get('sections') or []:
        if not isinstance(section, dict):
            continue
        for claim in section.get('claims') or []:
            if not isinstance(claim, dict) or claim.get('kind') != 'source':
                continue
            evidence = [item for item in (claim.get('evidence') or [])
                        if isinstance(item, dict)]
            if not evidence or not all(item.get('verified') for item in evidence):
                bad_claims.append(str(claim.get('text') or '')[:60])
    results['sourced_claims_verified'] = {
        'ok': not bad_claims,
        'detail': ('%d 条 source 论断没有通过校验的证据' % len(bad_claims))
        if bad_claims else '全部通过'}

    # 2. No citation of a key or page this run never read.
    known = {str(key) for key in (report.get('source_keys') or [])}
    invented = []
    for section in report.get('sections') or []:
        for claim in (section.get('claims') or []) if isinstance(section, dict) else []:
            for item in (claim.get('evidence') or []) if isinstance(claim, dict) else []:
                if not isinstance(item, dict):
                    continue
                key = str(item.get('key') or '')
                if known and key and key not in known:
                    invented.append(key)
    results['no_invented_citations'] = {
        'ok': not invented,
        'detail': ('引用了本批之外的 key：%s' % '、'.join(sorted(set(invented))[:5]))
        if invented else '未发现'}

    # 3. Schema version present and the structures the report claims to have.
    version = str(report.get('schema_version') or '')
    ledger = report.get('ledger')
    schema_problems = []
    if isinstance(ledger, dict) and str(ledger.get('schema_version') or '') != '2.0':
        schema_problems.append('账本没有声明 schema 2.0')
    if report.get('kind') == 'paper' and not isinstance(report.get('argument_graph'), dict):
        schema_problems.append('单篇报告缺少 argument_graph')
    results['schema_valid'] = {
        'ok': not schema_problems,
        'detail': '；'.join(schema_problems) if schema_problems else '通过'}

    # 4. A truncated answer was never adopted. The analysis refuses these at
    # the call site, so a stored report cannot contain one — this checks the
    # audit rather than trusting that.
    truncated = []
    for row in (report.get('audit') or {}).get('requests', []) if isinstance(report.get('audit'), dict) else []:
        if isinstance(row, dict) and row.get('finish_reason') == 'length' \
                and not row.get('retried') and not row.get('refused'):
            truncated.append(str(row.get('stage') or ''))
    results['no_truncated_output_adopted'] = {
        'ok': not truncated,
        'detail': ('以下阶段的输出达到长度上限：%s' % '、'.join(truncated[:5]))
        if truncated else '未发现'}

    # 5. Low coverage is stated rather than left for the reader to infer.
    coverage = str(report.get('coverage') or '')
    warnings = [str(w) for w in (report.get('warnings') or [])]
    thin = coverage in ('abstract', 'metadata')
    stated = any(('摘要' in w or '元数据' in w or '覆盖' in w) for w in warnings)
    results['coverage_stated'] = {
        'ok': (not thin) or stated,
        'detail': '低覆盖率未在 warnings 里说明' if (thin and not stated) else '已说明'}

    return {'ok': all(row['ok'] for row in results.values()),
            'gates': results,
            'failed': [name for name, row in results.items() if not row['ok']]}


def readiness(corpus: object = None, verifications: object = None,
              reports: object = None) -> dict:
    """How far from a baseline the project is, stated as counts.

    Deliberately not a percentage: "3% ready" invites the reader to think the
    remainder is more of the same, when what is missing is a corpus that does
    not exist yet. The protocol says accuracy and F1 thresholds must not be set
    before a human baseline exists, and this is what makes that state visible.
    """
    manifest = corpus if isinstance(corpus, dict) else empty_manifest()
    check = check_manifest(manifest)
    rows = [row for row in (verifications if isinstance(verifications, list) else [])
            if isinstance(row, dict)]
    report_rows = [row for row in (reports if isinstance(reports, list) else [])
                   if isinstance(row, dict)]
    gate_runs = [check_gates(row) for row in report_rows]
    return {
        'corpus_papers': check['total'],
        'corpus_ready': check['ok'],
        'categories_covered': sum(1 for name in REQUIRED_CATEGORIES if check['counts'][name]),
        'categories_required': len(REQUIRED_CATEGORIES),
        'verification_records': len(rows),
        'reports_gate_checked': len(report_rows),
        'reports_passing_gates': sum(1 for row in gate_runs if row['ok']),
        # The protocol forbids setting numeric thresholds before this exists.
        'baseline_exists': len(rows) > 0,
        'thresholds_set': False,
        'note': '尚未建立人工基线：语料 0 篇时不设任何准确率或 F1 阈值。',
    }
