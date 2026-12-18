"""Import every mapped model here before creation and inspection use Base.metadata.

Registration must not depend on HTTP, MCP or a later repository import.
"""

from .base import Base, TimestampMixin
from .identity import StorageIdentity

__all__ = ["Base", "StorageIdentity", "TimestampMixin"]
