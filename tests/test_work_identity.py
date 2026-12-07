"""One paper, two routes, one work.

The identity used to prefer Zotero's key over the DOI, so a paper that
was in Zotero and also arrived from an external source was two members
of a corpus. The DOI is what says the same thing in every library, so it
comes first now, and the key is an alias.

The aliases are recorded with the member, because the identity is one
name and the work has several — and the recognition has to be possible
from either name.
"""
import pytest

from paper_roulette.corpus import aliases_for, normalize_doi, work_id_for
from paper_roulette.sources import _member


def test_the_same_paper_by_two_routes_is_one_work():
    by_both = work_id_for(zotero_key='AAAA0001', doi='10.1/x')
    by_doi = work_id_for(doi='10.1/x')
    assert by_both == by_doi


def test_the_aliases_record_both_names():
    assert aliases_for(zotero_key='AAAA0001', doi='10.1/x') == ['doi:10.1/x', 'zotero:AAAA0001']


def test_a_member_carries_its_aliases():
    member = _member({'key': 'AAAA0001', 'title': '标题', 'doi': '10.1/x'},
                     {'source_type': 'zotero_all'})
    assert 'doi:10.1/x' in member.aliases
    assert 'zotero:AAAA0001' in member.aliases
    assert member.work_id == work_id_for(zotero_key='AAAA0001', doi='10.1/x')


def test_a_paper_without_a_doi_still_has_an_identity():
    member = _member({'key': 'AAAA0001', 'title': '标题'}, {'source_type': 'zotero_all'})
    assert member.work_id
    assert member.work_id == work_id_for(zotero_key='AAAA0001')
    assert member.aliases == ['zotero:AAAA0001']


def test_two_different_papers_have_different_identities():
    assert work_id_for(zotero_key='AAAA0001') != work_id_for(zotero_key='AAAA0002')
    assert work_id_for(doi='10.1/x') != work_id_for(doi='10.1/y')


def test_the_identity_does_not_leak_where_the_paper_came_from():
    """A digest, so the shape of the id says nothing."""
    identity = work_id_for(zotero_key='AAAA0001', doi='10.1/x')
    assert 'AAAA0001' not in identity
    assert '10.1' not in identity


def test_a_doi_is_the_same_doi_however_it_is_spelled():
    for spelling in ('10.1/X', '10.1/x', 'https://doi.org/10.1/X',
                     'http://dx.doi.org/10.1/X', 'doi:10.1/X', '10.1/X.'):
        assert normalize_doi(spelling) == '10.1/x'


def test_an_empty_doi_is_not_a_doi():
    assert normalize_doi('') == ''
    assert normalize_doi(None) == ''
    assert work_id_for(zotero_key='', doi='', external_id='') == ''
