"""Construct services only after the application has verified its storage."""

from dataclasses import dataclass

from ..database.session import Database
from .equipment.devices import EquipmentService
from .equipment.setups import EquipmentSetupService
from .equipment.tokens import EquipmentTokens


@dataclass(frozen=True, slots=True)
class Services:
    equipment: EquipmentService
    equipment_setups: EquipmentSetupService


def build_services(database: Database, *, runtime_id: str) -> Services:
    tokens = EquipmentTokens(runtime_id, database.instance_id)
    return Services(EquipmentService(database, tokens), EquipmentSetupService(database, tokens))
