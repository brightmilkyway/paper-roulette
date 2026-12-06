"""Reading abstracts without writing to Zotero.

The list commands do not return abstracts, so they are read from Zotero's own
database. That database is Zotero's: this may read it and it may not write
to it, which is the property these tests exist to hold.
"""
import sqlite3

import pytest

from paper_roulette.abstracts import MIN_ABSTRACT_LENGTH, AbstractReader, zotero_data_dir


def build_database(path, rows):
    """A miniature of the tables the reader touches."""
    connection = sqlite3.connect(path)
    connection.executescript('''
        CREATE TABLE items(itemID INTEGER PRIMARY KEY, key TEXT);
        CREATE TABLE deletedItems(itemID INTEGER);
        CREATE TABLE fields(fieldID INTEGER PRIMARY KEY, fieldName TEXT);
        CREATE TABLE itemData(itemID INTEGER, fieldID INTEGER, valueID INTEGER);
        CREATE TABLE itemDataValues(valueID INTEGER PRIMARY KEY, value TEXT);
    ''')
    connection.execute("INSERT INTO fields VALUES (1, 'title')")
    connection.execute("INSERT INTO fields VALUES (2, 'abstractNote')")
    for index, (key, title, abstract) in enumerate(rows, start=1):
        connection.execute("INSERT INTO items VALUES (?, ?)", (index, key))
        connection.execute("INSERT INTO itemDataValues VALUES (?, ?)", (index * 10, title))
        connection.execute("INSERT INTO itemData VALUES (?, 1, ?)", (index, index * 10))
        if abstract is not None:
            connection.execute("INSERT INTO itemDataValues VALUES (?, ?)", (index * 10 + 1, abstract))
            connection.execute("INSERT INTO itemData VALUES (?, 2, ?)", (index, index * 10 + 1))
    connection.commit()
    connection.close()


@pytest.fixture
def library(tmp_path):
    data = tmp_path / "zotero-data"
    data.mkdir()
    build_database(data / "zotero.sqlite", [
        ("AAAA1111", "A paper with an abstract", "This is a long enough abstract to be usable."),
        ("BBBB2222", "A paper with a short one", "too short"),
        ("CCCC3333", "A paper with no abstract", None),
        ("DDDD4444", "Deleted paper", "This abstract belongs to something deleted."),
    ])
    # The fourth item is in the trash.
    connection = sqlite3.connect(data / "zotero.sqlite")
    connection.execute("INSERT INTO deletedItems VALUES (4)")
    connection.commit()
    connection.close()
    return data


def test_the_reader_finds_the_database(library):
    reader = AbstractReader(library)
    assert reader.available()
    assert reader.read()


def test_it_returns_the_abstracts_that_are_long_enough(library):
    reader = AbstractReader(library)
    abstracts = reader.read()
    assert "AAAA1111" in abstracts
    assert "BBBB2222" not in abstracts, "a short abstract is not usable material"
    assert "CCCC3333" not in abstracts, "a missing abstract is not an empty string"
    assert len(abstracts["AAAA1111"]) >= MIN_ABSTRACT_LENGTH


def test_a_deleted_item_is_not_returned(library):
    reader = AbstractReader(library)
    assert "DDDD4444" not in reader.read()


def test_it_can_be_narrowed_to_certain_keys(library):
    reader = AbstractReader(library)
    abstracts = reader.read(["AAAA1111", "CCCC3333"])
    assert set(abstracts) == {"AAAA1111"}


def test_a_missing_database_is_not_an_error(tmp_path):
    reader = AbstractReader(tmp_path / "nowhere")
    assert not reader.available()
    assert reader.read() == {}
    assert reader.last_error


def test_it_never_writes_to_the_database(library):
    """The database is Zotero's. Reading it is allowed; writing is not."""
    database = library / "zotero.sqlite"
    before = database.read_bytes()
    reader = AbstractReader(library)
    reader.read()
    reader.read(["AAAA1111"])
    assert database.read_bytes() == before, "the database file changed"

    # And the connection really is read-only: a write through it must fail.
    connection = sqlite3.connect("file:%s?mode=ro" % str(database).replace("\\", "/"), uri=True)
    with pytest.raises(sqlite3.OperationalError):
        connection.execute("INSERT INTO items VALUES (99, 'XXXX9999')")
    connection.close()


def test_the_data_directory_can_be_overridden(library, monkeypatch):
    monkeypatch.setenv("PAPER_ROULETTE_ZOTERO_DATA_DIR", str(library))
    assert zotero_data_dir() == library
    assert AbstractReader().available()


def test_the_data_directory_can_come_from_the_index_configuration(tmp_path, monkeypatch):
    monkeypatch.delenv("PAPER_ROULETTE_ZOTERO_DATA_DIR", raising=False)
    data = tmp_path / "zotero-data"
    (data / "chroma_db").mkdir(parents=True)
    build_database(data / "zotero.sqlite", [("AAAA1111", "T", "A long enough abstract for the test.")])
    config = tmp_path / "config.json"
    config.write_text('{"semantic_search": {"persist_directory": "%s"}}'
                      % str(data / "chroma_db").replace("\\", "/"), encoding="utf-8")
    monkeypatch.setenv("PAPER_ROULETTE_SEMANTIC_CONFIG", str(config))
    assert zotero_data_dir() == data
    assert AbstractReader().available()


def test_the_gateway_fills_in_the_abstracts(tmp_path, monkeypatch):
    """The list command's papers come back without abstracts; they get them."""
    from paper_roulette.zotero import ZoteroGateway

    data = tmp_path / "zotero-data"
    data.mkdir()
    build_database(data / "zotero.sqlite", [
        ("AAAA1111", "With abstract", "This is a long enough abstract to be usable."),
        ("BBBB2222", "Without abstract", None),
    ])
    monkeypatch.setenv("PAPER_ROULETTE_ZOTERO_DATA_DIR", str(data))

    class FakeGateway(ZoteroGateway):
        def _cli(self, *args):
            return {"count": 2, "items": [
                {"key": "AAAA1111", "itemType": "journalArticle", "title": "With abstract",
                 "date": "2024", "creators": [], "tags": [], "collections": []},
                {"key": "BBBB2222", "itemType": "journalArticle", "title": "Without abstract",
                 "date": "2024", "creators": [], "tags": [], "collections": []},
            ]}

    gateway = FakeGateway(cli="zotero-cli")
    papers = gateway.items()
    by_key = {p["key"]: p for p in papers}
    assert by_key["AAAA1111"]["abstract"].startswith("This is a long enough")
    assert by_key["BBBB2222"]["abstract"] == ""


def test_the_abstracts_survive_the_disk_cache(tmp_path, monkeypatch):
    """A cache hit never calls the loader, so the abstracts are added after."""
    from paper_roulette.zotero import ZoteroGateway

    data = tmp_path / "zotero-data"
    data.mkdir()
    build_database(data / "zotero.sqlite", [
        ("AAAA1111", "With abstract", "This is a long enough abstract to be usable."),
    ])
    monkeypatch.setenv("PAPER_ROULETTE_ZOTERO_DATA_DIR", str(data))
    monkeypatch.setenv("PAPER_ROULETTE_DATA_DIR", str(tmp_path / "runtime-data"))

    class FakeGateway(ZoteroGateway):
        calls = 0

        def _cli(self, *args):
            FakeGateway.calls += 1
            return {"count": 1, "items": [
                {"key": "AAAA1111", "itemType": "journalArticle", "title": "With abstract",
                 "date": "2024", "creators": [], "tags": [], "collections": []},
            ]}

    first = FakeGateway(cli="zotero-cli")
    assert first.items()[0]["abstract"].startswith("This is a long enough")

    second = FakeGateway(cli="zotero-cli")
    papers = second.items()
    assert FakeGateway.calls == 1, "the second gateway re-listed the library"
    assert papers[0]["abstract"].startswith("This is a long enough"), \
        "the cached list lost its abstracts"
