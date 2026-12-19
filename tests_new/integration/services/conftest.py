from contextlib import contextmanager

import pytest

from astrophoto_new.core.config.media import MediaSettings
from astrophoto_new.services.assets.service import AssetService
from astrophoto_new.services.assets.tokens import AssetTokens
from astrophoto_new.services.media import MediaRuntime, decoding
from astrophoto_new.storage.layout import StorageLayout
from astrophoto_new.storage.media import ManagedMediaFiles
from astrophoto_new.storage.runtime import StorageBinding


@pytest.fixture
def asset_files(tmp_path):
    root = tmp_path / ".astrophoto"
    root.mkdir()
    return ManagedMediaFiles(StorageLayout(root))


@pytest.fixture
def asset_service(database, asset_files):
    return AssetService(database, AssetTokens("asset-service-test", database.instance_id), asset_files)


class InlineRunner:
    def __init__(self, database, settings):
        self.settings = settings
        self.database = database
        self.jobs = {}

    @contextmanager
    def acquire_storage(self):
        yield StorageBinding(self.database.instance_id, object())

    def submit(self, operation_id, work):
        self.jobs[operation_id] = work

    def request_cancel(self, _operation_id):
        return True


@pytest.fixture
def make_media(database, asset_service, asset_files):
    def create(settings=None):
        settings = settings or MediaSettings()
        runner = InlineRunner(database, settings)
        service = MediaRuntime(
            database=database,
            assets=asset_service,
            files=asset_files,
            runner=runner,
            settings=settings,
            runtime_id="asset-service-test",
        )
        return service, runner

    return create


def probe_fits(_path, _media_type, *, max_probe_units):
    facts = decoding.MediaFacts(
        file_format="fits",
        size_bytes=12,
        width=2,
        height=2,
        channels=1,
        pixel_representation="mono",
        cfa_pattern=None,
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
