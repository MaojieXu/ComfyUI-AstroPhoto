"""Load immutable startup settings without opening storage or starting MCP."""

import tomllib
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from ..errors import ConfigurationError, FailureEvidence
from .database import DatabaseSettings
from .logging import LoggingSettings


class ProjectMetadata(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True, str_min_length=1)

    name: str
    version: str


def _default_home() -> Path:
    return Path.home() / ".astrophoto"


class _Environment(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASTROPHOTO_", env_ignore_empty=True, frozen=True)

    data_home: Path = Field(default_factory=_default_home)


class AppSettings(BaseModel):
    model_config = ConfigDict(frozen=True)

    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    extension_id: str
    version: str
    data_home: Path = Field(default_factory=_default_home)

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


def _load_identity(path: Path) -> ProjectMetadata:
    try:
        with path.open("rb") as stream:
            project = tomllib.load(stream)["project"]
        return ProjectMetadata.model_validate(project)
    except OSError as exc:
        raise ConfigurationError(diagnostic=FailureEvidence("load_identity", "metadata_read_failed")) from exc
    except ValidationError as exc:
        raise _validation_failure("load_identity", exc) from exc
    except (KeyError, tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ConfigurationError(diagnostic=FailureEvidence("load_identity", "metadata_invalid")) from exc


def load_config(*, metadata_path: Path | None = None) -> AppSettings:
    """Only the data root comes from the process environment."""
    metadata = _load_identity(metadata_path or Path(__file__).resolve().parents[4] / "pyproject.toml")
    try:
        return AppSettings(extension_id=metadata.name, version=metadata.version, data_home=_Environment().data_home)
    except ValidationError as exc:
        raise _validation_failure("load_config", exc) from exc
    except RuntimeError as exc:
        raise ConfigurationError(diagnostic=FailureEvidence("resolve_data_home", "home_unavailable")) from exc
