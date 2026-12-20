"""Deliver committed library changes through the ComfyUI event channel."""


def bind_library_events(database, host) -> None:
    def notify() -> None:
        host.send_sync("astrophoto.library_changed", {})

    database.on_library_changed = notify
    database.on_equipment_changed = lambda: host.send_sync("astrophoto.equipment_changed", {})
