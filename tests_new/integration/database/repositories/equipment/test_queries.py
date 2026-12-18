import pytest

from astrophoto_new.database.repositories.equipment.devices import list_devices
from astrophoto_new.database.repositories.equipment.setups import list_setups


@pytest.mark.parametrize(
    ("keyword", "names"),
    [
        ("ASi2600", ["Main", "A"]),
        ("镜", ["镜筒"]),
        ("STRASSE", ["B"]),
        ("%", ["B"]),
        ("_", ["B"]),
        ("private note", []),
    ],
)
def test_literal_search_on_new_reader_and_writer_connections(database, catalog, keyword, names):
    with database.write() as tx:
        assert [row.name for row in list_devices(tx.session, keyword=keyword).items] == names
    with database.read() as session:
        assert [row.name for row in list_devices(session, keyword=keyword).items] == names


@pytest.mark.parametrize(
    ("query", "order", "expected"),
    [
        (list_devices, "original", ["Main", "镜筒", "A", "B", "Ha", "Focus"]),
        (list_devices, "alphabetical", ["A", "B", "Focus", "Ha", "Main", "镜筒"]),
        (list_setups, "original", ["Zulu", "Gamma"]),
        (list_setups, "alphabetical", ["Gamma", "Zulu"]),
    ],
)
def test_stable_pages_under_tied_timestamps(database, catalog, query, order, expected):
    key = None
    for offset, name in enumerate(expected):
        with database.read() as session:
            page = query(session, sort=order, after=key, limit=1)
            assert [item.name for item in page.items] == [name]
            assert page.total == len(expected)
            key = page.next_key
            assert (key is None) == (offset == len(expected) - 1)
    with database.read() as session:
        empty = query(session, sort=order, after=("~~~~", "z") if order == "original" else ("龍龍", "z"))
        assert empty.items == [] and empty.total == len(expected) and empty.next_key is None
