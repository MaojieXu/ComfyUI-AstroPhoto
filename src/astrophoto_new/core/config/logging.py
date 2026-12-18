from pydantic import BaseModel, ConfigDict, Field


class LoggingSettings(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True)

    retained_sessions: int = Field(default=10, ge=0)
    slow_background_request_ms: int = Field(default=2000, ge=0)


DEFAULT_LOGGING = LoggingSettings()
