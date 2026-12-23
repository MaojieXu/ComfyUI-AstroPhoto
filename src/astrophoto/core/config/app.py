"""Load immutable startup settings without opening storage or starting MCP."""

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from ..errors import ConfigurationError, FailureEvidence
from .cache import CacheSettings
from .database import DatabaseSettings
from .logging import LoggingSettings
from .media import MediaSettings


def _default_home() -> Path:
    return Path.home() / ".astrophoto"


class _Environment(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASTROPHOTO_", env_ignore_empty=True, frozen=True)

    data_home: Path = Field(default_factory=_default_home)


class AppSettings(BaseModel):
    model_config = ConfigDict(frozen=True)

    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    cache: CacheSettings = Field(default_factory=CacheSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    media: MediaSettings = Field(default_factory=MediaSettings)
    data_home: Path = Field(default_factory=_default_home)

    @property
    def image_demo(self) -> bool:
        expected = Path(__file__).resolve().parents[4] / ".artifact/image-demo/.astrophoto"
        if self.data_home != expected:
            return False
        if expected.resolve() != expected:
            raise ValueError("Image demo requires a dedicated physical data directory")
        return True

    @field_validator("data_home")
    @classmethod
    def validate_home(cls, value: Path) -> Path:
        path = value.expanduser()
        if not path.is_absolute() or "\x00" in str(path):
            raise ValueError("Expected an absolute data directory")
        return path


def _validation_failure(stage: str, exc: ValidationError) -> ConfigurationError:
    # Only expose declared field names and validation codes, never the input or exception context.
    fields = {
        str(error["loc"][0]): error["type"]
        for error in exc.errors(include_input=False, include_context=False, include_url=False)
        if error["loc"]
    }
    return ConfigurationError(details={"fields": fields}, diagnostic=FailureEvidence(stage, "invalid_settings"))


def load_config() -> AppSettings:
    """Only the data root comes from the process environment."""
    try:
        return AppSettings(data_home=_Environment().data_home)
    except ValidationError as exc:
        raise _validation_failure("load_config", exc) from exc
    except RuntimeError as exc:
        raise ConfigurationError(diagnostic=FailureEvidence("resolve_data_home", "home_unavailable")) from exc
