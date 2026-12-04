import pytest

from paper_roulette.deposit import deposit, DepositError, source_line, build_note, _clean_doi


class FakeGateway:
    """Records every write so the test can assert what was touched."""

    def __init__(self, existing=None, import_text=None):
        self.existing = existing or []
        self.import_text = import_text or ''
        self.calls = []
        self.collections = {'C1': '期刊动态 · Test'}
        self.extra = {k: '' for k in (existing[0].get('key') if existing else 'NEWKEY1')}
        self.notes = {}

    def find_by_doi(self, doi):
        self.calls.append(('find_by_doi', doi))
        return [dict(item) for item in self.existing if item.get('doi') == doi]

    def import_doi(self, doi):
        self.calls.append(('import_doi', doi))
        return {'text': self.import_text or 'Item key: `NEWKEY01`'}

    def ensure_collection(self, name, parent_key=None):
        self.calls.append(('ensure_collection', name))
        return self.collections.get('C1', 'C1'), False

    def collection_contains(self, key, collection_key):
        self.calls.append(('collection_contains', key, collection_key))
        return any(call[0] == 'add_to_collection' for call in self.calls)

    def add_to_collection(self, key, collection_key):
        self.calls.append(('add_to_collection', key, collection_key))
        return True

    def get_extra(self, key):
        return self.extra.get(key, '')

    def set_extra(self, key, extra):
        self.calls.append(('set_extra', key, extra))
        self.extra[key] = extra
        return extra

    def add_tags(self, key, tags):
        self.calls.append(('add_tags', key, tuple(tags)))
        return list(tags)

    def has_child_note(self, key, marker):
        return bool(self.notes.get(key))

    def add_child_note(self, key, markdown):
        self.calls.append(('add_child_note', key))
        self.notes[key] = markdown
        return 'NOTEKEY1'


ENTRY = {'external_id': 'x1', 'title': 'A Title', 'journal': 'Journal of Things',
         'doi': '10.1234/abc', 'date': '2026-01-02', 'url': 'https://doi.org/10.1234/abc',
         'abstract': 'Some abstract.', 'source': 'Crossref'}


def test_doi_cleanup_and_source_line():
    assert _clean_doi('https://doi.org/10.1234/abc') == '10.1234/abc'
    assert _clean_doi('not a doi') == ''
    assert source_line('Journal of Things', 'ISSN 1234-5678') == 'Journal Watch: Journal of Things (ISSN 1234-5678)'


def test_note_records_why_it_was_kept():
    note = build_note(ENTRY, translated_title='译名', reason='方法接近', journal='Journal of Things', source_id='ISSN 1')
    assert '为什么留下它' in note
    assert '10.1234/abc' in note
    assert '译名' in note
    assert '方法接近' in note
    assert 'Paper Roulette' in note


def test_deposit_creates_item_and_writes_provenance():
    gateway = FakeGateway()
    report = deposit(gateway, ENTRY, collection_name='期刊动态 · Journal of Things',
                      reason='方法接近', translated_title='译名', source_id='ISSN 1')
    assert report['item_key'] == 'NEWKEY01'
    assert report['created'] is True
    assert report['extra_written'] is True
    assert report['notes_written'] == ['Paper Roulette']
    assert report['tags_added'] == ['Paper Roulette']
    assert report['collection_added'] is True
    kinds = [call[0] for call in gateway.calls]
    assert kinds.count('import_doi') == 1
    assert 'set_extra' in kinds and 'add_child_note' in kinds and 'add_tags' in kinds


def test_deposit_is_idempotent_for_existing_item():
    gateway = FakeGateway(existing=[{'key': 'EXIST001', 'doi': '10.1234/abc'}])
    gateway.extra['EXIST001'] = 'Journal Watch: Journal of Things (ISSN 1)'
    gateway.notes['EXIST001'] = 'Paper Roulette ...'
    report = deposit(gateway, ENTRY, collection_key='C1')
    assert report['created'] is False
    assert report['already_in_library'] is True
    assert report['extra_written'] is False
    assert report['notes_written'] == []
    kinds = [call[0] for call in gateway.calls]
    assert 'import_doi' not in kinds


def test_deposit_never_overwrites_existing_extra():
    gateway = FakeGateway(existing=[{'key': 'EXIST001', 'doi': '10.1234/abc'}])
    gateway.extra['EXIST001'] = 'Citation Key: EN-2077'
    report = deposit(gateway, ENTRY, collection_key='C1')
    assert report['extra_written'] is False
    assert any('extra' in w for w in report['warnings'])


def test_deposit_rejects_missing_doi():
    gateway = FakeGateway()
    with pytest.raises(DepositError):
        deposit(gateway, dict(ENTRY, doi=''))


def test_deposit_reports_unresolvable_doi():
    gateway = FakeGateway(import_text='DOI not found on CrossRef: 10.1234/abc')
    with pytest.raises(DepositError) as excinfo:
        deposit(gateway, ENTRY)
    assert 'Crossref' in str(excinfo.value)
