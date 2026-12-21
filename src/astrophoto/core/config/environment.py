"""Host-owned preferences, independent of the selected library."""

from pathlib import Path
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .app import AppSettings
from .mcp import DEFAULT_MCP_PORT
from .media import MediaSettings
from .preview import PreviewSettings

_MIB = 1024**2
_MEDIA = MediaSettings()
_PREVIEW = PreviewSettings()


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    choices: ClassVar[dict[str, list[int]]] = {
        "conversion_workers": list(range(1, 9)),
        "conversion_memory_bytes": [n * 1024**3 for n in (1, 2, 4, 8, 16)],
        "max_decoded_bytes": [n * _MIB for n in (256, 512, 1024, 2048)],
        "hover_delay_ms": [0, 120, 300, 500],
        "preview_compute_factor": [1, 2, 4, 8, 16, 32],
        "max_edge": [256, 512, 1024, 2048, 4096, 8192, 0],
        "cache_bytes": [n * _MIB for n in (32, 64, 128, 256)],
    }
    conversion_workers: int = _MEDIA.conversion_workers
    conversion_memory_bytes: int = _MEDIA.conversion_memory_bytes
    max_decoded_bytes: int = _MEDIA.max_decoded_bytes
    hover_enabled: bool = True
    node_auto_preview: bool = True
    hover_delay_ms: int = 120
    preview_compute_factor: int = 2
    max_edge: int = _PREVIEW.max_edge
    cache_bytes: int = _PREVIEW.cache_bytes
    data_home: str = Field(default_factory=lambda: str(AppSettings().data_home), min_length=1)
    mcp_port: int = Field(default=DEFAULT_MCP_PORT, ge=1, le=65535)

    @model_validator(mode="after")
    def validate_options(self) -> "Preferences":
        for name, choices in self.choices.items():
            if getattr(self, name) not in choices:
                raise ValueError(name)
        AppSettings.validate_home(Path(self.data_home))
        return self

    def media(self, base: MediaSettings) -> MediaSettings:
        return base.model_copy(update=self.model_dump(include={"conversion_workers", "conversion_memory_bytes", "max_decoded_bytes"}))

    def preview(self) -> PreviewSettings:
        return PreviewSettings(max_edge=self.max_edge, cache_bytes=self.cache_bytes)


class SavedEnvironment(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)
    revision: int = Field(default=0, ge=0)
    values: Preferences = Field(default_factory=Preferences)
    software: dict[str, bool] = Field(default_factory=dict)
    software_paths: dict[str, str] = Field(default_factory=dict)
