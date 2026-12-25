"""Create independent application instances. Each test owns startup and shutdown."""

import pytest

from astrophoto.app import AstroPhotoApplication
from astrophoto.core.config import RuntimeAppSettings


@pytest.fixture
def host_application_factory(tmp_path):
    """Create isolated host applications bound to the temporary data root.

    Args:
        tmp_path: Temporary data root directory supplied by pytest.
    """

    def create_host_application(*, library_services_factory=None):
        """Create one isolated application without opening storage yet.

        Args:
            library_services_factory: Optional production service factory override.

        Returns:
            Newly constructed AstroPhoto application instance.
        """
        return AstroPhotoApplication(
            RuntimeAppSettings(library_root_path=tmp_path),
            is_trusted_local_host=True,
            library_services_factory=library_services_factory,
        )

    return create_host_application
