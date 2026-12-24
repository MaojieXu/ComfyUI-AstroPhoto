from contextlib import contextmanager

import pytest

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.services.assets.service import AssetService
from astrophoto.services.assets.tokens import AssetTokens
from astrophoto.services.media import MediaRuntime, decoding
from astrophoto.storage.library.layout import LibraryStorageLayout
from astrophoto.storage.library.runtime import LibraryServiceBinding
from astrophoto.storage.media import ManagedMediaPaths


@pytest.fixture
def asset_files(tmp_path):
    root = tmp_path / ".astrophoto"
    root.mkdir()
    return ManagedMediaPaths(LibraryStorageLayout(root))


@pytest.fixture
def asset_service(isolated_transaction_manager, asset_files):
    return AssetService(
        isolated_transaction_manager, AssetTokens("asset-service-test", isolated_transaction_manager.library_instance_id), asset_files
    )


class InlineRunner:
    def __init__(self, database, settings):
        self.settings = settings
        self.database = database
        self.jobs = {}

    @contextmanager
    def acquire_storage(self):
        yield LibraryServiceBinding(self.database.library_instance_id, object())

    def submit(self, operation_id, work):
        self.jobs[operation_id] = work

    def request_cancel(self, _operation_id):
        return True


@pytest.fixture
def make_media(isolated_transaction_manager, asset_service, asset_files):
    def create(settings=None):
        settings = settings or RuntimeMediaSettings()
        runner = InlineRunner(isolated_transaction_manager, settings)
        service = MediaRuntime(
            database=isolated_transaction_manager,
            assets=asset_service,
            files=asset_files,
            runner=runner,
            settings=settings,
            runtime_id="asset-service-test",
        )
        return service, runner

    return create


def probe_fits(_path, _media_type, *, original_name=None):
    facts = decoding.MediaFacts(
        file_format="fits",
        size_bytes=12,
        width=2,
        height=2,
        channels=1,
        pixel_representation="mono",
        bit_depth=16,
        sample_type="int16",
        media_properties={"hdu_count": 1},
    )
    return decoding.ProbeResult(
        action="copy",
        source_format="fits",
        internal_format="fits",
        pixel_representation="mono",
        source_bit_depth=16,
        linearity="unknown",
        media_properties=facts.media_properties,
        estimated_output_bytes=facts.size_bytes,
        warnings=(),
        blockers=(),
        facts=facts,
    )


@pytest.fixture
def fits_probe(monkeypatch):
    monkeypatch.setattr(decoding, "probe", probe_fits)
