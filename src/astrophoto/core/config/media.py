"""Internal limits for long-running media operations."""

from pydantic import BaseModel, ConfigDict, Field

MAX_MEDIA_PLAN_ITEMS = 10_000


class MediaSettings(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True)

    max_workers: int = Field(default=1, ge=1, le=4)
    import_checkpoint_files: int = Field(default=64, ge=1)
    conversion_workers: int = Field(default=4, ge=1, le=8)
    conversion_memory_bytes: int = Field(default=2 * 1024**3, gt=0)
    # Decoded pixels, contiguous copy, in-memory FITS and validation buffer.
    conversion_buffer_factor: int = Field(default=4, ge=1)
    max_pending: int = Field(default=4, ge=0, le=32)
    preview_ttl_seconds: int = Field(default=1800, gt=0, le=86400)
    export_destination_ttl_seconds: int = Field(default=300, gt=0, le=3600)
    max_upload_bytes: int = Field(default=16 * 1024**3, gt=0)
    max_plan_items: int = Field(default=MAX_MEDIA_PLAN_ITEMS, gt=0, le=MAX_MEDIA_PLAN_ITEMS)
    max_decoded_bytes: int = Field(default=512 * 1024**2, gt=0)

    @property
    def import_pixel_budget(self) -> int:
        """Share the working-set estimate across concurrently admitted operations."""
        return self.conversion_memory_bytes // self.max_workers // self.conversion_buffer_factor
