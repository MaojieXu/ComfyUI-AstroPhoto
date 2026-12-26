"""Shared application lifetime and protocol headers for isolated tests."""

from contextlib import asynccontextmanager

from astrophoto.api.middleware.security import INSTANCE_IDENTIFIER_HEADER as INSTANCE_IDENTIFIER_HEADER
from astrophoto.api.middleware.security import RUNTIME_IDENTIFIER_HEADER as RUNTIME_IDENTIFIER_HEADER

LOCAL_AUTHENTICATION_HEADERS = {"X-AstroPhoto-Local": "1"}


@asynccontextmanager
async def run_test_application(isolated_application_instance):
    """Run a configured test application and release it after the last assertion.

    Args:
        isolated_application_instance: Application with any required registrations already installed.

    Yields:
        The same application after its startup sequence.
    """
    await isolated_application_instance.start_application_lifecycle()
    try:
        yield isolated_application_instance
    finally:
        await isolated_application_instance.close_application_lifecycle()


@asynccontextmanager
async def open_test_application(application_data_root_path):
    """Create the application with isolated storage and release it after use.

    Args:
        application_data_root_path: Temporary data home assigned to the isolated application.
    """
    from astrophoto.app import AstroPhotoApplication
    from astrophoto.core.config import RuntimeAppSettings

    isolated_application_instance = AstroPhotoApplication(
        RuntimeAppSettings(library_root_path=application_data_root_path),
        is_trusted_local_host=True,
    )
    async with run_test_application(isolated_application_instance):
        yield isolated_application_instance
