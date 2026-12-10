"""Detecting prose that repeats its *organisation*, not just its wording.

The first layer in `prose_variety` measures surface repetition: shared phrases,
uniform section sizes, repeated openers. It caught the failure it was built for
— 32 of 58 sentences using one template — and it cannot see the next one.

What it cannot see
------------------

A report can pass every surface check and still be a list. Measured on the
four-paper synthesis: the paragraphs had varied lengths, no shared template,
no repeated openers, and the report still walked through the papers one at a
time, four times, in different words. Surface variety went up; the organisation
did not change. That is the difference this module measures.

Three shapes it detects, all of them structural:

* **Serial treatment** — consecutive paragraphs each taking one paper as their
  subject. This is the "paper A says…, paper B says…, paper C says…" pattern
  with the connective changed. A comparison should organise by question, not by
  paper; when it organises by paper, the reader has to do the comparing.
* **Repeated rhetorical move** — consecutive paragraphs performing the same
  job. Six paragraphs that each "introduce and qualify" are one paragraph
  written six times.
* **Restated conclusion** — a later paragraph reaching the same conclusion as an
  earlier one, which is how a report pads without saying anything new.

What it deliberately does not do
--------------------------------

No score, and no claim about quality. These are structural observations with a
finding attached; whether the prose is good is a question for a reader, and the
comparison in Phase 4 exists for it. Treating a detector's count as a quality
score is the mistake this project has already made once with CR-POS.
"""
from __future__ import annotations

import re

#: Two consecutive paragraphs on the same paper is normal — a paragraph may
#: need a second pass. Three in a row is a walk-through.
SERIAL_RUN = 3

#: Below this many paragraphs there is no organisation to judge.
MIN_PARAGRAPHS = 4

#: A conclusion repeated with this much wording overlap is a restatement rather
#: than a related point.
RESTATE_OVERLAP = 0.55


def _norm(text: object) -> str:
    return re.sub(r'\s+', '', str(text or ''))


def paragraphs_of(report: object) -> list[dict]:
    """Every paragraph in a report, in reading order, with its section."""
    out: list[dict] = []
    for section in (report or {}).get('sections') or []:
        if not isinstance(section, dict):
            continue
        for paragraph in section.get('paragraphs') or []:
            if isinstance(paragraph, dict) and str(paragraph.get('text') or '').strip():
                out.append({'text': str(paragraph.get('text') or '').strip(),
                            'heading': str(section.get('heading') or ''),
                            'refs': [str(ref) for ref in (paragraph.get('claim_refs') or [])]})
    return out


def paper_of_ref(ref: str) -> str:
    """The paper a claim ref belongs to.

    Batch refs are namespaced `paper:sN.cM`; single-paper refs are bare. A bare
    ref belongs to the one paper the report is about, so it returns a constant
    rather than an empty string — otherwise every single-paper report would look
    like it never mentions a paper.
    """
    text = str(ref or '')
    if ':' in text:
        return text.split(':', 1)[0]
    return '_single'


def subject_paper(paragraph: dict) -> str:
    """Which paper a paragraph is mainly about, judged from its claim refs.

    A paragraph whose refs span several papers is *comparing*, not presenting
    one paper, and returns an empty string. That distinction is the whole point:
    serial treatment is paragraphs that each have one subject.

    Reads `claim_refs`, which is what a written paragraph carries. A first
    version read a `refs` key that only the internal helper builds, so on real
    reports every paragraph looked like it had no subject and nothing was ever
    flagged.
    """
    refs = paragraph.get('claim_refs')
    if refs is None:
        refs = paragraph.get('refs')
    papers = {paper_of_ref(ref) for ref in (refs or [])}
    papers.discard('')
    # A single-paper report has one paper by definition, so every paragraph
    # mentions it. Counting that as serial treatment would flag every
    # single-paper report ever produced, which is most of them.
    papers.discard('_single')
    return papers.pop() if len(papers) == 1 else ''


def serial_runs(paragraphs: list[dict]) -> list[dict]:
    """Runs of consecutive paragraphs each devoted to a single paper.

    Returns the runs of length `SERIAL_RUN` or more, which is where a comparison
    has turned into a series of introductions.
    """
    if len(paragraphs) < MIN_PARAGRAPHS:
        return []
    runs: list[dict] = []
    current: list[int] = []
    current_paper = ''
    for index, paragraph in enumerate(paragraphs):
        paper = subject_paper(paragraph)
        if paper and paper == current_paper:
            current.append(index)
            continue
        # A new subject ends the run. Recording it before moving on is the part
        # that a first version got wrong: it reset the run and then started a
        # fresh one, so a run of exactly three was never reported.
        if len(current) >= SERIAL_RUN:
            runs.append({'paper': current_paper, 'start': current[0],
                         'length': len(current)})
        current = [index] if paper else []
        current_paper = paper
    if len(current) >= SERIAL_RUN:
        runs.append({'paper': current_paper, 'start': current[0],
                     'length': len(current)})
    return runs


def repeated_moves(paragraphs: list[dict], plan: object = None) -> list[dict]:
    """Consecutive paragraphs doing the same job.

    Read from the plan's `move` where available, and from the paragraph's own
    `move` field otherwise — a report written without a plan can still be
    checked, it just has less to go on.
    """
    if len(paragraphs) < MIN_PARAGRAPHS:
        return []
    beats = {str(beat.get('id') or ''): str(beat.get('move') or '')
             for beat in ((plan or {}).get('beats') or [])
             if isinstance(beat, dict)}
    moves = []
    for paragraph in paragraphs:
        move = str(paragraph.get('move') or '')
        if not move:
            move = beats.get(str(paragraph.get('beat') or ''), '')
        moves.append(move)
    if not any(moves):
        return []
    runs: list[dict] = []
    current_move = moves[0]
    length = 1
    for move in moves[1:]:
        if move and move == current_move:
            length += 1
            continue
        if current_move and length >= 3:
            runs.append({'move': current_move, 'length': length})
        current_move = move
        length = 1
    if current_move and length >= 3:
        runs.append({'move': current_move, 'length': length})
    return runs


def restatements(paragraphs: list[dict]) -> list[dict]:
    """Later paragraphs that conclude what an earlier one already concluded.

    Compared on character shingles over the whole paragraph rather than on
    tokens, because the restatement in question keeps the wording and changes
    the order.
    """
    if len(paragraphs) < 3:
        return []
    found: list[dict] = []
    for i, earlier in enumerate(paragraphs):
        a = _shingles(earlier['text'])
        if not a:
            continue
        for j in range(i + 1, len(paragraphs)):
            b = _shingles(paragraphs[j]['text'])
            if not b:
                continue
            overlap = len(a & b) / len(a | b)
            if overlap >= RESTATE_OVERLAP:
                found.append({'earlier': i, 'later': j, 'overlap': round(overlap, 3)})
    return found


def _shingles(text: str, size: int = 6) -> set[str]:
    compact = re.sub(r'\s+', '', text)
    if len(compact) < size:
        return set()
    return {compact[i:i + size] for i in range(len(compact) - size + 1)}


def heading_spread(paragraphs: list[dict]) -> int:
    """How many distinct sections the paragraphs are spread over.

    One paragraph per section across six sections reads as a template with the
    content filled in; several paragraphs in fewer sections reads as an
    argument that needed room.
    """
    return len({paragraph['heading'] for paragraph in paragraphs})


def assess(report: object, plan: object = None) -> dict:
    """Structural findings about how the report is organised.

    Returns ``{'findings', 'metrics'}``. No level, no score: this is a report
    about shape, and the caller decides what to do with it. The temptation to
    turn it into a pass/fail was resisted on purpose — a structural finding is
    a prompt to look, not a verdict.
    """
    paragraphs = paragraphs_of(report)
    metrics = {
        'paragraphs': len(paragraphs),
        'sections_with_paragraphs': heading_spread(paragraphs),
        'serial_runs': serial_runs(paragraphs),
        'repeated_moves': repeated_moves(paragraphs, plan),
        'restatements': restatements(paragraphs),
    }
    findings: list[str] = []
    for run in metrics['serial_runs']:
        findings.append(
            '连续逐篇介绍：第 %d 段起有 %d 段各自只讲一篇（%s），'
            '读者得自己做比较。' % (run['start'] + 1, run['length'], run['paper']))
    for run in metrics['repeated_moves']:
        findings.append(
            '连续做同一件事：有 %d 段都在执行「%s」这一动作，'
            '论述没有推进。' % (run['length'], run['move']))
    for row in metrics['restatements']:
        findings.append(
            '重复结论：第 %d 段与第 %d 段说了同一件事（重合 %.0f%%）。'
            % (row['earlier'] + 1, row['later'] + 1, row['overlap'] * 100))
    return {'findings': findings, 'metrics': metrics}


def advice(assessment: object) -> str:
    """What to ask for when the organisation, not the wording, is the problem.

    Says to re-plan rather than to rewrite. Rewording a walk-through produces a
    walk-through in better sentences, which is what the first attempt at this
    project actually did.
    """
    result = assessment if isinstance(assessment, dict) else {}
    if not result.get('findings'):
        return ''
    return ('这份报告的组织方式有问题，需要重新规划论述，而不是改写句子。\n'
            + '\n'.join('  - ' + item for item in result['findings'])
            + '\n\n重新规划时：按问题或按维度组织，不要按论文组织；'
              '每段的 purpose 要说明它推进了什么，而不只是它讲了谁。')
