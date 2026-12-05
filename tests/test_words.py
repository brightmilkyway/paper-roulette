"""Tests for the vocabulary bubble backend (`paper_roulette.words`).

Contract under test:

- ``count`` is *paper coverage*, never word frequency.
- ``source`` tells a tag term from a title term.
- Stop words are applied to titles only; tags are never filtered.
- Chinese titles are segmented with jieba; without jieba the module still
  works and says so.
- Words covering most of the library are dropped.
- The same input always gives the same output.

Nothing here touches the network or the Zotero library: the tests drive
the module with literal paper dicts.
"""
from __future__ import annotations

import importlib

import pytest

from paper_roulette import words


# --------------------------------------------------------------------- helpers

def paper(key, title="", tags=()):
    """One paper as `ZoteroGateway.items()` returns it."""
    return {"key": key, "title": title, "tags": list(tags)}


def by_term(terms):
    """Index an extract_terms() result by term."""
    return {entry["term"]: entry for entry in terms}


def corpus(total=10, *, tagged=0, tag=None, titled=0, title=""):
    """A library of `total` papers with controlled term coverage.

    The untagged, untitled papers are the point: a term that sits on every
    paper of the library carries no discriminating power and is dropped, so
    a fixture that wants a term to survive has to leave room for it not to
    be universal. ``tagged`` papers carry the tag, ``titled`` papers carry
    the title, and both counts are fractions of ``total``.
    """
    papers = []
    for index in range(total):
        tags = [tag] if (tag and index < tagged) else []
        heading = title if index < titled else ""
        papers.append(paper(f"P{index:07d}", heading, tags))
    return papers


# ------------------------------------------------------------------ coverage

def test_count_is_paper_coverage_not_word_frequency():
    """A tag repeated on one paper covers one paper, not three."""
    papers = [paper("AAAA0001", "First paper", ["认知诗学", "认知诗学", "认知诗学"])]
    papers += corpus(9)
    terms = by_term(words.extract_terms(papers, min_papers=1))
    assert terms["认知诗学"]["count"] == 1
    assert terms["认知诗学"]["papers"] == ["AAAA0001"]


def test_a_tag_on_two_papers_counts_two_not_three():
    """One paper carries the tag twice, the other once: two papers covered."""
    papers = [
        paper("AAAA0001", "First paper", ["认知诗学", "认知诗学"]),
        paper("BBBB0002", "Second paper", ["认知诗学"]),
    ]
    papers += corpus(8)
    terms = by_term(words.extract_terms(papers, min_papers=1))
    assert terms["认知诗学"]["count"] == 2
    assert terms["认知诗学"]["papers"] == ["AAAA0001", "BBBB0002"]


def test_repeated_tag_on_one_paper_counts_once():
    papers = [paper("AAAA0001", "Only paper", ["digital humanities", "digital humanities"])]
    papers += corpus(9)
    terms = by_term(words.extract_terms(papers, min_papers=1))
    assert terms["digital humanities"]["count"] == 1


def test_papers_list_holds_the_covering_keys():
    papers = corpus(10, tagged=3, tag="shared")
    terms = by_term(words.extract_terms(papers))
    assert terms["shared"]["papers"] == ["P0000000", "P0000001", "P0000002"]


def test_papers_list_is_capped_at_twenty():
    papers = corpus(50, tagged=25, tag="popular")
    terms = by_term(words.extract_terms(papers))
    assert len(terms["popular"]["papers"]) == 20


# -------------------------------------------------------------------- source

def test_source_distinguishes_tag_from_title():
    papers = corpus(10, tagged=3, tag="数字人文", titled=4, title="Machine learning in poetry")
    terms = by_term(words.extract_terms(papers))
    assert terms["数字人文"]["source"] == "tag"
    assert terms["machine"]["source"] == "title"


def test_a_tag_word_is_labelled_tag_even_when_titles_also_use_it():
    """A word the user tags more often than the titles use stays a tag word."""
    papers = corpus(10, tagged=5, tag="empathy", titled=4, title="Empathy in the studio")
    terms = by_term(words.extract_terms(papers))
    assert terms["empathy"]["source"] == "tag"


def test_a_stray_tag_does_not_relabel_a_title_word():
    """One paper's tag must not call a widely-used title word a tag word.

    The label sits next to the count, so it has to agree with it: a word
    that eight titles use is a title word even if one paper also carries
    it as a tag.
    """
    papers = corpus(10, tagged=1, tag="social", titled=5, title="Social life")
    entry = by_term(words.extract_terms(papers))["social"]
    assert entry["source"] == "title"
    assert entry["tag_papers"] == 1
    assert entry["title_papers"] == 5


def test_untagged_title_word_is_labelled_title():
    papers = corpus(10, tagged=3, tag="something", titled=5, title="Reading and writing")
    terms = by_term(words.extract_terms(papers))
    assert terms["reading"]["source"] == "title"


def test_each_term_reports_how_many_papers_each_source_contributes():
    """A term labelled 'tag' may still be carried partly by titles."""
    papers = corpus(10, tagged=5, tag="empathy", titled=4, title="Empathy in the studio")
    entry = by_term(words.extract_terms(papers))["empathy"]
    assert entry["source"] == "tag"
    assert entry["tag_papers"] == 5
    assert entry["title_papers"] == 4
    # The four titled papers are also among the five tagged ones.
    assert entry["count"] == 5


def test_a_pure_title_term_reports_no_tag_papers():
    papers = corpus(10, tagged=2, tag="other", titled=5, title="Reading and writing")
    entry = by_term(words.extract_terms(papers))["reading"]
    assert entry["tag_papers"] == 0
    assert entry["title_papers"] == 5


def test_singular_and_plural_are_one_bubble():
    """"model" and "models" are one concept, not two half-sized bubbles."""
    papers = corpus(10, tagged=3, tag="models")
    papers[3]["tags"] = ["model"]
    papers[4]["tags"] = ["model"]
    terms = words.extract_terms(papers)
    # One bubble covers all five papers, shown with the commoner spelling.
    assert len(terms) == 1
    assert terms[0]["count"] == 5
    assert terms[0]["term"] in ("model", "models")


def test_a_word_already_singular_is_not_merged():
    """"analysis" must not be folded into "analys"."""
    papers = corpus(10, tagged=3, tag="analysis")
    papers[3]["tags"] = ["analyses"]
    terms = by_term(words.extract_terms(papers))
    assert "analysis" in terms


# --------------------------------------------------------------- stop words

def test_english_stop_words_are_filtered_from_titles():
    papers = corpus(10, titled=5, title="The Study of AI")
    terms = by_term(words.extract_terms(papers))
    assert "the" not in terms
    assert "study" not in terms
    assert "AI" in terms


def test_english_stop_word_list_contains_the_required_words():
    required = {
        "the", "a", "an", "of", "and", "or", "in", "on", "for", "to",
        "with", "by", "from", "at", "as", "is", "are", "was", "were", "be",
        "been", "this", "that", "these", "those", "its", "their", "we",
        "our", "which", "how", "why", "what", "when", "where", "can", "may",
        "will", "using", "based", "via", "toward", "towards", "new",
        "novel",
    }
    assert required <= words.STOPWORDS_EN


def test_chinese_stop_word_list_contains_the_required_words():
    required = {
        "的", "了", "在", "和", "是", "也", "都", "就", "而", "及", "与",
        "对", "从", "把", "被", "这", "那", "其", "之", "可以", "我们",
        "他们", "这个", "那个", "一个", "一种", "以及", "如何", "什么",
        "为什么", "如果", "因此", "但是", "而且", "虽然", "同时", "基于",
        "通过", "对于", "关于", "进行", "提出", "表明", "研究", "论文",
        "本文",
    }
    assert required <= words.STOPWORDS_ZH


def test_tags_are_not_stop_word_filtered():
    """A user who tags a paper "研究" means it; a title with 研究 does not."""
    papers = corpus(10, tagged=3, tag="研究")
    terms = by_term(words.extract_terms(papers))
    assert "研究" in terms
    assert terms["研究"]["source"] == "tag"


def test_acronyms_survive_but_short_words_do_not():
    papers = corpus(10, titled=5, title="AI and DH in the studio")
    terms = by_term(words.extract_terms(papers))
    assert "AI" in terms
    assert "DH" in terms


# ---------------------------------------------------------- Chinese handling

def test_chinese_title_is_segmented_into_multi_character_terms():
    """jieba's dictionary changes over time, so assert shape, not exact words."""
    papers = corpus(10, titled=5, title="认知诗学视域下人工智能仿写的作者身份判断")
    terms = words.extract_terms(papers)
    chinese = [
        entry["term"] for entry in terms
        if any("一" <= char <= "鿿" for char in entry["term"])
    ]
    assert chinese, "expected at least one Chinese term from a Chinese title"
    assert all(len(term) >= 2 for term in chinese)


def test_chinese_stop_words_are_filtered_from_titles():
    papers = corpus(10, titled=5, title="关于人工智能的研究")
    terms = by_term(words.extract_terms(papers))
    assert "关于" not in terms
    assert "研究" not in terms


# -------------------------------------------------------------- min_papers

def test_min_papers_drops_terms_seen_only_once():
    papers = corpus(10, tagged=3, tag="repeated")
    papers[9]["tags"] = ["lonely"]
    terms = by_term(words.extract_terms(papers))
    assert "repeated" in terms
    assert "lonely" not in terms


def test_min_papers_can_be_raised():
    """A bar of three papers drops the two-paper term, keeps the three-paper one."""
    papers = corpus(10, tagged=2, tag="twice")
    for index in (7, 8, 9):
        papers[index]["tags"] = ["thrice"]
    terms = by_term(words.extract_terms(papers, min_papers=3))
    assert "twice" not in terms
    assert "thrice" in terms


def test_min_papers_keeps_a_term_that_meets_the_bar():
    """Two of ten papers is 20% coverage, well under the 60% cutoff."""
    papers = corpus(10, tagged=2, tag="twice")
    terms = by_term(words.extract_terms(papers, min_papers=3))
    assert "twice" not in terms

    papers = corpus(10, tagged=4, tag="four")
    terms = by_term(words.extract_terms(papers, min_papers=3))
    assert "four" in terms


# ------------------------------------------------------------- over-coverage

def test_terms_covering_most_of_the_library_are_dropped():
    """A word on 8 of 10 papers cannot discriminate anything.

    The library has to be big enough for the strict rule to apply; a small
    set relaxes it, which is covered by its own test below.
    """
    papers = corpus(40, tagged=32, tag="everywhere")
    terms = by_term(words.extract_terms(papers))
    assert "everywhere" not in terms


def test_a_term_at_the_coverage_boundary_is_kept():
    """24 of 40 papers is exactly 60%, which is not "more than half"."""
    papers = corpus(40, tagged=24, tag="common")
    terms = by_term(words.extract_terms(papers))
    assert "common" in terms


# ------------------------------------------------------- small libraries

def test_a_small_library_relaxes_the_coverage_rule():
    """Two papers, two shared tags: the cloud must not come back empty.

    In a set of two papers every term covers 100% of it, so the strict
    rule would empty the cloud and the user could not tell a broken
    filter from a broken scope.
    """
    papers = [
        paper("AAAA0001", "First", ["alpha", "shared"]),
        paper("BBBB0002", "Second", ["beta", "shared"]),
    ]
    cloud = words.term_cloud(papers)
    assert cloud["terms"], "a two-paper library must still produce bubbles"
    assert "shared" in {entry["term"] for entry in cloud["terms"]}
    assert cloud["coverage_relaxed"] is True
    assert any("放宽" in warning for warning in cloud["warnings"])


def test_a_small_library_still_hides_the_relaxation_from_nobody():
    """The front end has to be able to tell a broad word from a strict one."""
    cloud = words.term_cloud([
        paper("AAAA0001", "First", ["alpha"]),
        paper("BBBB0002", "Second", ["alpha"]),
    ])
    assert cloud["coverage_relaxed"] is True
    assert any("放宽" in warning for warning in cloud["warnings"])


def test_a_small_library_keeps_a_universal_word():
    """In a relaxed library even a broad word stays.

    Dropping it would empty the cloud again, which is the very thing the
    relaxation exists to prevent. The warning says the words are broad.
    """
    papers = [
        paper("AAAA0001", "First", ["everywhere"]),
        paper("BBBB0002", "Second", ["everywhere"]),
    ]
    cloud = words.term_cloud(papers)
    assert "everywhere" in {entry["term"] for entry in cloud["terms"]}
    assert cloud["coverage_relaxed"] is True
    assert any("放宽" in warning for warning in cloud["warnings"])


def test_a_small_library_respects_min_papers():
    """The relaxation covers the coverage rule only.

    ``min_papers`` is a caller-specified parameter; quietly ignoring it
    would make the result depend on the library size in a way nobody
    asked for.
    """
    papers = [
        paper("AAAA0001", "First", ["alpha"]),
        paper("BBBB0002", "Second", ["beta"]),
    ]
    cloud = words.term_cloud(papers)
    assert cloud["terms"] == []

    relaxed = words.term_cloud(papers, min_papers=1)
    assert {entry["term"] for entry in relaxed["terms"]} >= {"alpha", "beta"}


def test_a_large_library_keeps_the_strict_rule():
    """The relaxation must not change how a full library behaves."""
    papers = corpus(40, tagged=32, tag="everywhere")
    cloud = words.term_cloud(papers)
    assert cloud["coverage_relaxed"] is False
    assert "everywhere" not in {entry["term"] for entry in cloud["terms"]}
    assert cloud["dropped_by_coverage"] >= 1


# --------------------------------------------------------------- determinism

def test_two_calls_return_identical_results():
    papers = corpus(10, tagged=3, tag="认知诗学", titled=4, title="Cognitive poetics and AI")
    first = words.extract_terms(papers)
    second = words.extract_terms(papers)
    assert first == second


def test_ordering_is_count_descending_then_term_ascending():
    papers = corpus(10, tagged=3, tag="shared")
    for index in range(3):
        papers[index]["tags"] = ["shared"]
    papers[5]["tags"] = ["other"]
    papers[6]["tags"] = ["other"]
    papers[7]["tags"] = ["other"]
    terms = words.extract_terms(papers)
    counts = [entry["count"] for entry in terms]
    assert counts == sorted(counts, reverse=True)
    for left, right in zip(terms, terms[1:]):
        if left["count"] == right["count"]:
            assert left["term"] <= right["term"]


def test_term_cloud_is_stable_across_calls():
    papers = corpus(10, tagged=3, tag="topic", titled=4, title="Title of a paper")
    assert words.term_cloud(papers) == words.term_cloud(papers)


# ------------------------------------------------------------------- limit

def test_limit_caps_the_number_of_terms():
    papers = []
    for index in range(10):
        papers.append(paper(f"P{index:07d}", f"Paper number {index}", [f"topic{index}"]))
        papers.append(paper(f"Q{index:07d}", f"Paper number {index}", [f"topic{index}"]))
    assert len(words.extract_terms(papers, limit=5)) == 5


# -------------------------------------------------------------- term_cloud

def test_term_cloud_reports_the_library_shape():
    papers = corpus(10, tagged=3, tag="认知诗学", titled=4, title="Cognitive poetics")
    cloud = words.term_cloud(papers)
    assert cloud["total_papers"] == 10
    assert cloud["total_terms"] == len(cloud["terms"])
    assert set(cloud["sources"]) == {"tag", "title"}
    assert cloud["sources"]["tag"]["terms"] >= 1


def test_term_cloud_warns_when_nothing_survives():
    cloud = words.term_cloud([paper("AAAA0001", "Lonely", ["once"])])
    assert cloud["terms"] == []
    assert cloud["warnings"]


# ------------------------------------------------------- query_from_terms

def test_query_joins_terms_with_spaces():
    assert words.query_from_terms(["认知诗学", "数字人文"]) == "认知诗学 数字人文"


def test_query_deduplicates_and_trims():
    assert words.query_from_terms(["  文学  ", "文学", "LITERATURE", "literature"]) == "文学 LITERATURE"


def test_query_drops_empty_entries():
    assert words.query_from_terms(["", "   ", "real"]) == "real"


def test_query_of_nothing_is_empty():
    assert words.query_from_terms([]) == ""
    assert words.query_from_terms(["", "  "]) == ""


def test_query_caps_the_number_of_terms():
    picked = [f"term{index}" for index in range(40)]
    query = words.query_from_terms(picked)
    assert len(query.split()) == 20


def test_query_caps_the_character_length():
    query = words.query_from_terms(["x" * 100 for _ in range(10)])
    assert len(query) <= words.MAX_QUERY_CHARS


def test_query_truncates_a_single_overlong_term():
    query = words.query_from_terms(["y" * 500])
    assert len(query) == words.MAX_QUERY_CHARS


# ------------------------------------------------------- jieba degradation

def test_module_survives_a_broken_jieba(monkeypatch):
    """With jieba unavailable the module still works, without Chinese titles."""
    def broken_import():
        raise ImportError("No module named 'jieba'")

    monkeypatch.setattr(words, "_import_jieba", broken_import)
    words._reset_jieba_cache()
    try:
        assert not words.jieba_available()
        assert words.jieba_error()

        papers = corpus(10, tagged=3, tag="标签", titled=4,
                        title="认知诗学视域下人工智能仿写的作者身份判断")
        terms = by_term(words.extract_terms(papers))
        # The tag survives; the Chinese title text does not produce terms.
        assert "标签" in terms
        assert all(
            not any("一" <= char <= "鿿" for char in entry["term"])
            for entry in terms.values() if entry["source"] == "title"
        )

        cloud = words.term_cloud(papers)
        assert cloud["jieba_available"] is False
        assert any("jieba" in warning for warning in cloud["warnings"])
    finally:
        monkeypatch.undo()
        words._reset_jieba_cache()


def test_broken_jieba_is_not_retried_for_every_title(monkeypatch):
    """A failed import is remembered, not repeated per title."""
    calls = []

    def broken_import():
        calls.append(1)
        raise ImportError("No module named 'jieba'")

    monkeypatch.setattr(words, "_import_jieba", broken_import)
    words._reset_jieba_cache()
    try:
        papers = [paper(f"P{index:07d}", "标题 with words", []) for index in range(5)]
        words.extract_terms(papers)
        words.extract_terms(papers)
        assert len(calls) == 1
    finally:
        monkeypatch.undo()
        words._reset_jieba_cache()


def test_jieba_module_is_cached_after_the_first_use():
    """The segmenter is a module-level singleton, not rebuilt per call."""
    words._reset_jieba_cache()
    try:
        first = words._jieba()
        assert first is not None
        assert words._jieba() is first
    finally:
        words._reset_jieba_cache()


def test_jieba_is_loaded_lazily():
    """Importing the module must not pay for the dictionary."""
    module = importlib.reload(words)
    assert module._jieba_module is None
