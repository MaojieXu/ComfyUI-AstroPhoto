"""Project installed SDK registrations into the host's software settings."""

from collections import Counter
from collections.abc import Callable

from ..core.config.environment import SavedEnvironment
from ..core.error_catalog import ErrorCode
from ..core.errors import AstroPhotoError
from ..node_sdk import Registration, SoftwareBundle
from ..schemas.software import Group, SoftwareItem, SoftwareList, Toggle
from .environment import Environment


class Software:
    def __init__(self, environment: Environment | None):
        self.environment = environment
        self.notify: Callable[[], None] | None = None
        self.items: dict[str, SoftwareItem] = {}

    def install(self, bundles: tuple[SoftwareBundle, ...], entries: tuple[Registration, ...]) -> None:
        for bundle in bundles:
            groups = Counter(node.category or bundle.name for node in bundle.nodes)
            self.items[bundle.id] = SoftwareItem(
                id=bundle.id,
                name=bundle.name,
                description=bundle.description,
                enabled=bundle.enabled_by_default,
                node_ids=[entry.node.node_id for entry in entries if entry.bundle is bundle],
                groups=[Group(name=name, count=count) for name, count in groups.items()],
            )

    def enabled(self, bundle: SoftwareBundle) -> bool:
        if self.environment and bundle.id in self.items:
            return self.environment.saved.software.get(bundle.id, bundle.enabled_by_default)
        return bundle.enabled_by_default

    def snapshot(self, saved: SavedEnvironment | None = None) -> SoftwareList:
        if saved is None:
            saved = self.environment.saved if self.environment else SavedEnvironment()
        return SoftwareList(
            revision=saved.revision,
            items=[item.model_copy(update={"enabled": saved.software.get(item.id, item.enabled)}) for item in self.items.values()],
        )

    def toggle(self, key: str, change: Toggle) -> SoftwareList:
        if key not in self.items or not self.environment:
            raise AstroPhotoError(ErrorCode.RESOURCE_NOT_FOUND)
        saved = self.environment.set_software(key, change.enabled, self.items[key].enabled, change.expected_revision)
        if self.notify and saved.revision != change.expected_revision:
            self.notify()
        return self.snapshot(saved)
