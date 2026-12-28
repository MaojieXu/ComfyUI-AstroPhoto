"""Validated local operator settings, loaded once per application."""

from datetime import timedelta
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

from ..constants import HTTP_API_VERSION, IMAGE_PIXEL_DTYPE, IMAGE_TENSOR_LAYOUT, MAX_MEDIA_PLAN_ITEMS, NODE_SDK_VERSION


class RuntimeSettingsBase(
    BaseModel,
    extra="forbid",
    frozen=True,
    strict=True,
    allow_inf_nan=False,
    validate_default=True,
):
    """Reject typos and invalid scalar types before opening storage."""

    @classmethod
    def resolve_settings_wire_name(cls, settings_field_name: str) -> str:
        """Return the alias declared by this TOML section or HTTP projection.

        Args:
            settings_field_name: Python field name on this settings model.
        """
        settings_field_alias = cls.model_fields[settings_field_name].alias
        return settings_field_alias if isinstance(settings_field_alias, str) else settings_field_name


class RuntimeImageSettings(RuntimeSettingsBase):
    """Require the native IMAGE contract without converting archived pixels."""

    pixel_dtype_name: str = Field(
        default=IMAGE_PIXEL_DTYPE, alias="dtype", description="Native IMAGE computation type. Only float32 is supported."
    )
    tensor_layout_name: str = Field(
        default=IMAGE_TENSOR_LAYOUT,
        alias="layout",
        description="Native IMAGE axes: batch, height, width, channels (BHWC only).",
    )

    @model_validator(mode="after")
    def validate_image_native_contract(self) -> Self:
        """Reject unsupported matrix interpretations before opening any library."""
        if self.pixel_dtype_name != IMAGE_PIXEL_DTYPE or self.tensor_layout_name != IMAGE_TENSOR_LAYOUT:
            raise ValueError("Unsupported IMAGE contract")
        return self


class RuntimeProtocolSettings(RuntimeSettingsBase):
    """Match the HTTP and node contracts implemented by this build."""

    http_api_version: int = Field(
        default=HTTP_API_VERSION, alias="api_version", description="Required HTTP API revision. Must match this build."
    )
    node_sdk_version: int = Field(default=NODE_SDK_VERSION, description="Required AstroPhoto node SDK revision. Must match this build.")

    @model_validator(mode="after")
    def validate_protocol_contract_versions(self) -> Self:
        """Prevent configuration from advertising unimplemented protocols."""
        if self.http_api_version != HTTP_API_VERSION or self.node_sdk_version != NODE_SDK_VERSION:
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

    listener_host_address: Literal["127.0.0.1"] = Field(
        default="127.0.0.1",
        alias="host",
        description="Local PostgreSQL loopback address. Only 127.0.0.1 is supported.",
    )
    postgres_authentication_method: Literal["scram-sha-256"] = Field(
        default="scram-sha-256",
        alias="auth",
        description="Required password authentication method: scram-sha-256.",
    )
    startup_timeout_seconds: int = Field(
        default=30, alias="startup_seconds", description="PostgreSQL startup timeout in seconds (positive)."
    )
    shutdown_timeout_seconds: int = Field(
        default=30, alias="shutdown_seconds", description="PostgreSQL shutdown timeout in seconds (positive)."
    )
    connection_timeout_seconds: int = Field(
        default=5, alias="connect_seconds", description="Database connection timeout in seconds (positive)."
    )
    connection_pool_count: int = Field(default=3, alias="pool_size", description="Persistent connections per pool (at least 1).")
    connection_pool_overflow_count: int = Field(default=2, alias="max_overflow", description="Extra connections per pool (zero or more).")
    maximum_server_connection_count: int = Field(
        default=100,
        alias="max_connections",
        description=f"Server limit, at least {_POSTGRES_BUDGETED_POOL_COUNT} * (pool_size + max_overflow) + {_POSTGRES_RESERVED_CONNECTION_COUNT}.",
    )
    listener_port_attempt_count: int = Field(
        default=3, alias="port_attempts", description="Maximum automatic port selection attempts per startup (at least 1)."
    )
    postgres_major_version: int = Field(
        default=18,
        ge=18,
        le=18,
        alias="major",
        description="Required PostgreSQL major version. Editing this cannot upgrade a cluster.",
    )

    @model_validator(mode="after")
    def validate_postgres_connection_budget(self) -> Self:
        """Require positive timeouts and enough connections for both pools plus the server reserve."""
        positive_connection_limits = (
            self.startup_timeout_seconds,
            self.shutdown_timeout_seconds,
            self.connection_timeout_seconds,
            self.listener_port_attempt_count,
            self.connection_pool_count,
        )
        if min(positive_connection_limits) < 1:
            raise ValueError("Expected positive PostgreSQL limits")
        pooled_connection_count = _POSTGRES_BUDGETED_POOL_COUNT * (self.connection_pool_count + self.connection_pool_overflow_count)
        if (
            self.connection_pool_overflow_count < 0
            or self.maximum_server_connection_count < pooled_connection_count + _POSTGRES_RESERVED_CONNECTION_COUNT
        ):
            raise ValueError("Insufficient PostgreSQL connection budget")

        return self


RUNTIME_DEFAULT_POSTGRES_SETTINGS = RuntimePostgresSettings()


class RuntimeCacheSettings(RuntimeSettingsBase):
    """A zero cache ceiling uses available disk space."""

    cache_limit_bytes: int = Field(default=0, ge=0, description="Disk cache ceiling in bytes. Zero uses available space.")
    minimum_free_bytes: int = Field(default=512 * 1024**2, ge=0, description="Free disk reserve in bytes (zero or more).")


class RuntimePreviewLimits(RuntimeSettingsBase):
    """Bound the node preview caches and parallel overview rendering."""

    display_cache_bytes: int = Field(default=160 << 20, ge=0, description="Node preview pixel cache in bytes. Zero disables pixel caching.")
    resize_worker_count: int = Field(
        default=4, ge=1, alias="resize_workers", description="Maximum workers per overview resize (at least one)."
    )
    stretch_curve_cache_entries: int = Field(default=64, ge=0, description="Maximum cached stretch curves. Zero disables curve caching.")


RUNTIME_DEFAULT_PREVIEW_LIMITS = RuntimePreviewLimits()


class RuntimeLoggingSettings(RuntimeSettingsBase):
    """Log retention and slow request thresholds."""

    retained_session_log_count: int = Field(
        default=10, ge=0, alias="retained_sessions", description="Number of previous log sessions to keep (zero or more)."
    )
    slow_background_request_ms: int = Field(default=2000, ge=0, description="Slow background request threshold in milliseconds.")


RUNTIME_DEFAULT_LOGGING_SETTINGS = RuntimeLoggingSettings()


class RuntimeMediaLimits(RuntimeSettingsBase):
    """Operator limits independent of user conversion preferences."""

    media_worker_count: int = Field(default=1, ge=1, le=4, alias="max_workers", description="Parallel media operations (1 to 4).")
    import_checkpoint_files: int = Field(default=64, ge=1, description="Files per import checkpoint (at least 1).")
    # Decoded samples, HWC conversion, codec scratch space and compressed chunk.
    conversion_buffer_factor: int = Field(default=4, ge=1, description="Working buffers budgeted per decoded image (at least 1).")
    maximum_pending_operation_count: int = Field(
        default=4, ge=0, le=32, alias="max_pending", description="Queued media operations (0 to 32)."
    )
    preview_ttl_seconds: int = Field(default=1800, gt=0, le=86400, description="Media preview validity in seconds (1 to 86400).")
    export_destination_ttl_seconds: int = Field(
        default=300, gt=0, le=3600, description="Export destination validity in seconds (1 to 3600)."
    )
    max_upload_bytes: int = Field(default=16 * 1024**3, gt=0, description="Maximum bytes per uploaded file (positive).")
    max_plan_items: int = Field(
        default=MAX_MEDIA_PLAN_ITEMS, gt=0, le=MAX_MEDIA_PLAN_ITEMS, description="Maximum entries per media plan (1 to 10000)."
    )


class RuntimeArchiveSettings(RuntimeSettingsBase):
    """Set the independent Zarr serializer for long-term storage."""

    compression_codec_name: Literal["pco"] = Field(default="pco", alias="compression_codec", description="Lossless archival serializer.")
    compression_level_value: Literal[12] = Field(default=12, alias="compression_level", description="Pco level for archived frames.")


class RuntimeZarrSettings(RuntimeSettingsBase):
    """Select lossless Blosc settings for newly encoded image arrays."""

    runtime_archive_settings: RuntimeArchiveSettings = Field(default=RuntimeArchiveSettings(), alias="archive")

    compression_codec_name: Literal["lz4", "lz4hc", "blosclz", "zlib", "zstd"] = Field(
        default="lz4", alias="compression_codec", description="Blosc codec (lz4, lz4hc, blosclz, zlib or zstd)."
    )
    compression_level_value: int = Field(default=1, ge=0, le=9, alias="compression_level", description="Blosc level (0 to 9).")
    compression_shuffle_mode: Literal["noshuffle", "shuffle", "bitshuffle"] = Field(
        default="bitshuffle", alias="compression_shuffle", description="Blosc shuffle (noshuffle, shuffle or bitshuffle)."
    )


RUNTIME_DEFAULT_ZARR_SETTINGS = RuntimeZarrSettings()


class RuntimeMediaSettings(RuntimeMediaLimits):
    """Effective operation budget after applying user preferences."""

    runtime_zarr_settings: RuntimeZarrSettings = RUNTIME_DEFAULT_ZARR_SETTINGS
    conversion_worker_count: int = Field(default=4, ge=1, le=8, alias="conversion_workers")
    conversion_memory_bytes: int = Field(default=2 * 1024**3, gt=0)
    max_decoded_bytes: int = Field(default=512 * 1024**2, gt=0)

    @property
    def import_pixel_budget_bytes(self) -> int:
        """Share the working-set estimate across concurrently admitted operations."""
        return self.conversion_memory_bytes // self.media_worker_count // self.conversion_buffer_factor

    @property
    def import_preview_lifetime(self) -> timedelta:
        """Use the same duration for import previews and temporary upload grants."""
        return timedelta(seconds=self.preview_ttl_seconds)


class RuntimeSystemSettings(RuntimeSettingsBase):
    """Manual system.toml sections with validated defaults."""

    runtime_image_settings: RuntimeImageSettings = Field(default=RuntimeImageSettings(), alias="image")
    runtime_protocol_settings: RuntimeProtocolSettings = Field(default=RuntimeProtocolSettings(), alias="protocol")
    runtime_postgres_settings: RuntimePostgresSettings = Field(default=RUNTIME_DEFAULT_POSTGRES_SETTINGS, alias="postgres")
    runtime_logging_settings: RuntimeLoggingSettings = Field(default=RUNTIME_DEFAULT_LOGGING_SETTINGS, alias="logging")
    runtime_cache_settings: RuntimeCacheSettings = Field(default=RuntimeCacheSettings(), alias="cache")
    preview_runtime_limits: RuntimePreviewLimits = Field(default=RUNTIME_DEFAULT_PREVIEW_LIMITS, alias="preview")
    runtime_zarr_settings: RuntimeZarrSettings = Field(default=RUNTIME_DEFAULT_ZARR_SETTINGS, alias="zarr")
    media_runtime_limits: RuntimeMediaLimits = Field(default=RuntimeMediaLimits(), alias="media")
