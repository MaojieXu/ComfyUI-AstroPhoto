from pydantic import Field, field_serializer

from ..core.config.environment import Preferences
from .common import InputModel, OutputModel


class EnvironmentPatch(InputModel):
    expected_revision: int = Field(ge=0)
    changes: dict[str, int | str | bool | None] = Field(min_length=1)


class EnvironmentResult(OutputModel):
    revision: int
    values: Preferences
    defaults: Preferences
    choices: dict[str, list[int]]
    effective: Preferences
    sources: dict[str, str]
    restart_required: list[str]
    pixel_limit: int

    @field_serializer("values", "defaults", "effective")
    def complete_preferences(self, prefs: Preferences) -> dict[str, object]:
        # The HTTP envelope omits unset fields. Only the on-disk overrides are sparse.
        return prefs.model_dump()


class EnvironmentDetails(EnvironmentResult):
    storage: dict[str, int | bool | None]
