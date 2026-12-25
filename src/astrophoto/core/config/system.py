"""Validated local operator settings, loaded once per application."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..constants import HTTP_API_VERSION, IMAGE_PIXEL_DTYPE, IMAGE_TENSOR_LAYOUT, MAX_MEDIA_PLAN_ITEMS, NODE_SDK_VERSION


class RuntimeSettingsBase(BaseModel):
    """Reject typos and invalid scalar types before opening storage."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, allow_inf_nan=False, validate_default=True)


class RuntimeImageSettings(RuntimeSettingsBase):
    """Require the native IMAGE contract without converting archived pixels."""

    dtype: str = Field(default=IMAGE_PIXEL_DTYPE, description="Native IMAGE computation type. Only float32 is supported.")
    layout: str = Field(default=IMAGE_TENSOR_LAYOUT, description="Native IMAGE axes: batch, height, width, channels (BHWC only).")

    @model_validator(mode="after")
    def validate_image_native_contract(self) -> Self:
        """Reject unsupported matrix interpretations before opening any library."""
        if self.dtype != IMAGE_PIXEL_DTYPE or self.layout != IMAGE_TENSOR_LAYOUT:
            raise ValueError("Unsupported IMAGE contract")
        return self


class RuntimeProtocolSettings(RuntimeSettingsBase):
    """Match the HTTP and node contracts implemented by this build."""

    api_version: int = Field(default=HTTP_API_VERSION, description="Required HTTP API revision. Must match this build.")
    node_sdk_version: int = Field(default=NODE_SDK_VERSION, description="Required AstroPhoto node SDK revision. Must match this build.")

    @model_validator(mode="after")
    def validate_protocol_contract_versions(self) -> Self:
        """Prevent configuration from advertising unimplemented protocols."""
        if self.api_version != HTTP_API_VERSION or self.node_sdk_version != NODE_SDK_VERSION:
            raise ValueError("Unsupported protocol version")
        return self


class RuntimeDatabaseSettings(RuntimeSettingsBase):
    """Bound waits for application transactions on the local server."""

    lock_timeout_seconds: float = Field(default=3.0, ge=0, description="Database lock wait in seconds. Zero uses the minimum wait.")


RUNTIME_DEFAULT_DATABASE_SETTINGS = RuntimeDatabaseSettings()
_POSTGRES_BUDGETED_POOL_COUNT = 2
_POSTGRES_RESERVED_CONNECTION_COUNT = 5


class RuntimePostgresSettings(RuntimeDatabaseSettings):
    """Local cluster startup and client connection limits."""

    host: Literal["127.0.0.1"] = Field(default="127.0.0.1", description="Local PostgreSQL loopback address. Only 127.0.0.1 is supported.")
    auth: Literal["scram-sha-256"] = Field(default="scram-sha-256", description="Required password authentication method: scram-sha-256.")
    startup_seconds: int = Field(default=30, description="PostgreSQL startup timeout in seconds (positive).")
    shutdown_seconds: int = Field(default=30, description="PostgreSQL shutdown timeout in seconds (positive).")
    connect_seconds: int = Field(default=5, description="Database connection timeout in seconds (positive).")
    pool_size: int = Field(default=3, description="Persistent connections per pool (at least 1).")
    max_overflow: int = Field(default=2, description="Extra connections per pool (zero or more).")
    max_connections: int = Field(
        default=100,
        description=f"Server limit, at least {_POSTGRES_BUDGETED_POOL_COUNT} * (pool_size + max_overflow) + {_POSTGRES_RESERVED_CONNECTION_COUNT}.",
    )
    port_attempts: int = Field(default=3, description="Maximum automatic port selection attempts per startup (at least 1).")
    major: int = Field(default=18, ge=18, le=18, description="Required PostgreSQL major version. Editing this cannot upgrade a cluster.")

    @model_validator(mode="after")
    def validate_postgres_connection_budget(self) -> Self:
        """Require positive timeouts and enough connections for both pools plus the server reserve."""
        if min(self.startup_seconds, self.shutdown_seconds, self.connect_seconds, self.port_attempts, self.pool_size) < 1:
            raise ValueError("Expected positive PostgreSQL limits")
        pooled_connection_count = _POSTGRES_BUDGETED_POOL_COUNT * (self.pool_size + self.max_overflow)
        if self.max_overflow < 0 or self.max_connections < pooled_connection_count + _POSTGRES_RESERVED_CONNECTION_COUNT:
            raise ValueError("Insufficient PostgreSQL connection budget")

        return self


RUNTIME_DEFAULT_POSTGRES_SETTINGS = RuntimePostgresSettings()


class RuntimeZarrSettings(RuntimeSettingsBase):
    """Bound chunk size, compression and concurrent array operations."""

    format: int = Field(default=3, ge=3, le=3, description="Supported Zarr storage format: 3. Does not migrate existing files.")
    tile: int = Field(default=512, gt=0, description="Target Zarr chunk edge in pixels (positive).")
    zstd_level: int = Field(default=3, ge=0, le=22, description="Lossless Zstandard compression level (0 to 22).")
    concurrency: int = Field(default=4, gt=0, description="Zarr concurrent operations (at least 1).")


RUNTIME_DEFAULT_ZARR_SETTINGS = RuntimeZarrSettings()


class RuntimeCacheSettings(RuntimeSettingsBase):
    """A zero cache ceiling uses available disk space."""

    cache_limit_bytes: int = Field(default=0, ge=0, description="Disk cache ceiling in bytes. Zero uses available space.")
    minimum_free_bytes: int = Field(default=512 * 1024**2, ge=0, description="Free disk reserve in bytes (zero or more).")


class RuntimeLoggingSettings(RuntimeSettingsBase):
    """Log retention and slow request thresholds."""

    retained_sessions: int = Field(default=10, ge=0, description="Number of previous log sessions to keep (zero or more).")
    slow_background_request_ms: int = Field(default=2000, ge=0, description="Slow background request threshold in milliseconds.")


RUNTIME_DEFAULT_LOGGING_SETTINGS = RuntimeLoggingSettings()


class RuntimeMediaLimits(RuntimeSettingsBase):
    """Operator limits independent of user conversion preferences."""

    max_workers: int = Field(default=1, ge=1, le=4, description="Parallel media operations (1 to 4).")
    import_checkpoint_files: int = Field(default=64, ge=1, description="Files per import checkpoint (at least 1).")
    # Decoded pixels, contiguous copy, in-memory FITS and validation buffer.
    conversion_buffer_factor: int = Field(default=4, ge=1, description="Working buffers budgeted per decoded image (at least 1).")
    max_pending: int = Field(default=4, ge=0, le=32, description="Queued media operations (0 to 32).")
    preview_ttl_seconds: int = Field(default=1800, gt=0, le=86400, description="Media preview validity in seconds (1 to 86400).")
    export_destination_ttl_seconds: int = Field(
        default=300, gt=0, le=3600, description="Export destination validity in seconds (1 to 3600)."
    )
    max_upload_bytes: int = Field(default=16 * 1024**3, gt=0, description="Maximum bytes per uploaded file (positive).")
    max_plan_items: int = Field(
        default=MAX_MEDIA_PLAN_ITEMS, gt=0, le=MAX_MEDIA_PLAN_ITEMS, description="Maximum entries per media plan (1 to 10000)."
    )


class RuntimeMediaSettings(RuntimeMediaLimits):
    """Effective operation budget after applying user preferences."""

    conversion_workers: int = Field(default=4, ge=1, le=8)
    conversion_memory_bytes: int = Field(default=2 * 1024**3, gt=0)
    max_decoded_bytes: int = Field(default=512 * 1024**2, gt=0)

    @property
    def import_pixel_budget_bytes(self) -> int:
        """Share the working-set estimate across concurrently admitted operations."""
        return self.conversion_memory_bytes // self.max_workers // self.conversion_buffer_factor


class RuntimeSystemSettings(RuntimeSettingsBase):
    """Manual system.toml sections with validated defaults."""

    image: RuntimeImageSettings = RuntimeImageSettings()
    protocol: RuntimeProtocolSettings = RuntimeProtocolSettings()
    postgres: RuntimePostgresSettings = RUNTIME_DEFAULT_POSTGRES_SETTINGS
    zarr: RuntimeZarrSettings = RUNTIME_DEFAULT_ZARR_SETTINGS
    logging: RuntimeLoggingSettings = RUNTIME_DEFAULT_LOGGING_SETTINGS
    cache: RuntimeCacheSettings = RuntimeCacheSettings()
    media: RuntimeMediaLimits = RuntimeMediaLimits()
