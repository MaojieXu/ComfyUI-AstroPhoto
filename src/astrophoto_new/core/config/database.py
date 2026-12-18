from pydantic import BaseModel, ConfigDict, Field

# Fixed durability and integrity policy, never supplied by environment variables.
JOURNAL_MODE = "WAL"
FOREIGN_KEYS = "ON"
SYNCHRONOUS = "FULL"


class DatabaseSettings(BaseModel):
    model_config = ConfigDict(frozen=True, allow_inf_nan=False, strict=True)

    busy_timeout_seconds: float = Field(default=3.0, ge=0)
    backup_busy_timeout_seconds: float = Field(default=3.0, ge=0)
    backup_pages: int = Field(default=256, gt=0)


DEFAULT_DATABASE = DatabaseSettings()
