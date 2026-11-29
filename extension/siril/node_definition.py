"""Business node metadata used by the host, catalogue and locale generator."""

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class NodeDefinition:
    command: str
    node_id: str
    locale: dict
    load: Callable
    catalogue_overrides: dict | None = None

    def describe(self):
        from .commands import COMMANDS

        row = COMMANDS[self.command].describe()
        return {**row, "node_id": self.node_id, **(self.catalogue_overrides or {})}
