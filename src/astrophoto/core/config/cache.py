"""Session result limits in bytes. Zero ceiling uses available disk space."""

from pydantic import BaseModel, ConfigDict, Field


class CacheSettings(BaseModel):
    model_config = ConfigDict(frozen=True)

    cache_limit_bytes: int = Field(default=0, ge=0)
    minimum_free_bytes: int = Field(default=512 * 1024**2, ge=0)
    preview_compute_factor: int = Field(default=2, ge=1)
    preview_display_edge: int = Field(default=512, ge=1, le=2048)
