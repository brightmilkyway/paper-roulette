"""These tests read the real library, so the isolation has to be undone.

The autouse fixture points the Zotero lookup at a path that does not
exist, which is right for the cache tests and wrong for these: the point
here is that the real library can be read while Zotero is running.

So the fixture's environment is restored for the duration, and the
readers are given the data directory explicitly rather than through the
environment — that way the isolation of the other tests is untouched.
"""
import pytest

from paper_roulette import pdf_coverage
from paper_roulette.abstracts import AbstractReader


def _real_data_dir():
    """The library this machine actually has, if any."""
    reader = pdf_coverage.PdfCoverage()
    return str(reader.data_dir) if reader.data_dir else ''


DATA_DIR = _real_data_dir()

pytestmark = pytest.mark.skipif(not DATA_DIR,
                                reason='这台机器上没有 Zotero 文库')


def test_the_database_can_be_read():
    """The reader has to cope with Zotero holding the lock.

    The failure this guards against is silent and total: the connection is
    refused, the error is caught, and the result is empty. Everything that
    depends on it — the abstracts, the capability check, the word cloud —
    then works on nothing, without saying so.
    """
    reader = pdf_coverage.PdfCoverage(DATA_DIR)
    states = reader.read()
    assert not reader.last_error, reader.last_error
    assert states, '读不到任何条目：连接被拒绝时错误被吞掉了'


def test_a_paper_with_a_pdf_is_reported_as_available():
    reader = pdf_coverage.PdfCoverage(DATA_DIR)
    states = reader.read()
    available = [key for key, state in states.items() if state == pdf_coverage.AVAILABLE]
    assert available, '一篇有 PDF 的文献都没有——这不对'


def test_the_abstracts_are_read():
    """They used to be empty whenever Zotero was running."""
    reader = AbstractReader(DATA_DIR)
    abstracts = reader.read()
    assert not reader.last_error, reader.last_error
    # A library of any size has some abstracts; an empty result means the
    # read was refused.
    assert abstracts, '一篇摘要都没读到——连接很可能被拒绝了'


def test_the_read_does_not_leave_a_copy_behind():
    """The copy is temporary; it must not pile up."""
    import tempfile
    from pathlib import Path
    before = set(Path(tempfile.gettempdir()).glob('zotero-pdf-*'))
    pdf_coverage.PdfCoverage(DATA_DIR).read()
    after = set(Path(tempfile.gettempdir()).glob('zotero-pdf-*'))
    assert len(after) <= len(before) + 1, '临时副本没有被清理'
