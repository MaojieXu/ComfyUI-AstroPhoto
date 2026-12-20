from datetime import timedelta
from typing import Final

from pydantic import Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .app import _validation_failure

DEFAULT_MCP_PORT = 8765
MCP_HOST = "127.0.0.1"
MCP_PATH = "/mcp"
RETENTION = timedelta(minutes=30)
MAX_CLIENTS = 10
MAX_MCP_REFERENCES = 8192
ACTIVITY_DEBOUNCE_SECONDS = 0.25

# The host owns logging and the listener controls the SDK lifespan.
MCP_DEBUG: Final = False
MCP_JSON_RESPONSE: Final = False
MCP_SESSION_IDLE_TIMEOUT: Final = "auto"
UVICORN_WORKERS: Final = 1
UVICORN_LIFESPAN: Final = "off"
UVICORN_WEBSOCKETS: Final = "none"
UVICORN_PROXY_HEADERS: Final = False
UVICORN_LOG_CONFIG: Final = None
UVICORN_ACCESS_LOG: Final = False
GRACEFUL_SHUTDOWN_SECONDS = 5
WORKFLOW_TIMEOUT_SECONDS = 15
WORKFLOW_REPLY_LIMIT = 8 * 1024**2


class ListenerPort(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ASTROPHOTO_MCP_", env_ignore_empty=True, frozen=True, hide_input_in_errors=True)

    port: int = Field(default=DEFAULT_MCP_PORT, ge=1, le=65535)

    @field_validator("port", mode="before")
    @classmethod
    def validate_port(cls, value: object) -> object:
        if isinstance(value, str) and value.isascii() and value.isdecimal():
            return int(value)
        if type(value) is not int:
            raise ValueError("Expected a decimal port number")
        return value


class McpSettings(ListenerPort):
    graceful_shutdown_seconds: int = Field(default=GRACEFUL_SHUTDOWN_SECONDS, gt=0)

    @property
    def authority(self) -> str:
        return f"{MCP_HOST}:{self.port}"

    @property
    def origin(self) -> str:
        return f"http://{self.authority}"

    @property
    def url(self) -> str:
        return f"{self.origin}{MCP_PATH}"


def load_mcp_config(port: int | None = None) -> McpSettings:
    """Load independently so an invalid listener does not prevent application startup."""
    try:
        return McpSettings() if port is None else McpSettings(port=port)
    except ValidationError as exc:
        raise _validation_failure("load_mcp_config", exc) from exc
