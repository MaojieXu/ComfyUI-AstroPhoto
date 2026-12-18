import pytest
from sqlalchemy import event

from astrophoto_new.database.models import Equipment, EquipmentSetup, EquipmentSetupMember
from astrophoto_new.domain.equipment import name_key


@pytest.fixture
def catalog(database):
    # Fixed ties and opposite ID/name order exercise keyset boundaries and usage ordering.
    devices = [
        ("Main", "camera", "ASI2600", "active"),
        ("Backup", "camera", "ASI2600", "inactive"),
        ("镜筒", "primary_optics", "FRA500", "active"),
        ("A", "optical_accessory", "ASI2600 Adapter", "active"),
        ("B", "optical_accessory", "Straße_%", "active"),
        ("Ha", "filter", "Narrowband", "active"),
        ("SII", "filter", "Retired", "inactive"),
        ("Focus", "other", "EAF", "active"),
    ]
    groups = [("Zulu", "active"), ("Alpha", "inactive"), ("Gamma", "active")]
    ids = {name: i for i, (name, *_) in enumerate(devices + groups, 1)}
    stamp = "2026-12-18T10:00:00.000000Z"
    with database.write() as tx:
        for name, kind, product, status in devices:
            tx.session.add(
                Equipment(
                    id=ids[name],
                    name=name,
                    name_key=name_key(name),
                    product_name=product,
                    equipment_type=kind,
                    status=status,
                    created_at_utc=stamp,
                    notes="private note",
                )
            )
        for name, status in groups:
            tx.session.add(
                EquipmentSetup(id=ids[name], name=name, name_key=name_key(name), status=status, created_at_utc=stamp, notes="private note")
            )
        tx.session.flush()
        links = {
            "Zulu": [
                ("Main", "camera"),
                ("镜筒", "primary_optics"),
                ("B", "optical_accessory"),
                ("A", "optical_accessory"),
                ("Ha", "filter"),
                ("SII", "filter"),
                ("Focus", "other"),
            ],
            "Alpha": [("Main", "camera")],
            "Gamma": [("Backup", "camera")],
        }
        for group, members in links.items():
            positions = {}
            for item, role in members:
                position = positions.get(role, 0)
                tx.session.add(EquipmentSetupMember(setup_id=ids[group], equipment_id=ids[item], role=role, position=position))
                positions[role] = position + 1
    return ids


@pytest.fixture
def observe_reads():
    """Observe only business SELECTs on the current connection, after identity verification."""

    def observe(session):
        connection = session.connection()
        statements = []

        @event.listens_for(connection, "before_cursor_execute")
        def record(conn, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith("SELECT"):
                statements.append(statement)

        return statements

    return observe
