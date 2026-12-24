"""Shared application lifetime and protocol headers for isolated tests."""

from contextlib import asynccontextmanager

LOCAL = {"X-AstroPhoto-Local": "1"}
RUNTIME = "X-AstroPhoto-Runtime-ID"
INSTANCE = "X-AstroPhoto-Instance-ID"


@asynccontextmanager
async def application(root):
    """Create the application with isolated storage and release it after use."""
    from astrophoto.app import Application
    from astrophoto.core.config import RuntimeAppSettings

    app = Application(RuntimeAppSettings(data_home=root), trusted_local=True)
    await app.start()
    try:
        yield app
    finally:
        await app.close()
