"""Storage shared only by equipment contracts that leave the library empty."""

import pytest
from tests.support.temp_roots import open_isolated_appdata_root


@pytest.fixture(scope="session")
def equipment_query_root():
    """Reopen one empty library with a new application and new pools per contract.

    Yields:
        Worker-local directory owned by the fixture until the last application closes.
    """
    with open_isolated_appdata_root() as isolated_work_directory:
        yield isolated_work_directory
