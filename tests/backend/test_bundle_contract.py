from types import SimpleNamespace

import pytest

from astrophoto.workflow.preview.inspection import NodeTuning
from astrophoto.core.errors import StorageError
from astrophoto.app import AstroPhotoRuntime
from astrophoto.host.bundles import StorageHooks


@pytest.mark.parametrize("bundle", [None, SimpleNamespace(previews=None)])
def test_missing_optional_preview_capability_is_explicit(bundle):
    tuning = NodeTuning(SimpleNamespace(processing_bundle=bundle))
    with pytest.raises(StorageError) as error:
        _ = tuning.service
    assert error.value.code == "PREVIEW_UNAVAILABLE"


def test_runtime_owns_bundle_initialization_and_shutdown(tmp_path):
    capability = object()

    class Bundle:
        previews = capability

        def __init__(self):
            self.initialized = None
            self.stops = 0
            self.recoveries = 0
            self.storage_hooks = StorageHooks(self.initialize_storage, self.shutdown, self.recover_storage)

        def initialize_storage(self, storage):
            self.initialized = storage

        def recover_storage(self, storage):
            assert self.initialized is storage
            assert storage.db.path.is_file()
            self.recoveries += 1

        def shutdown(self):
            self.stops += 1

    bundle = Bundle()
    storage = AstroPhotoRuntime.initialize(tmp_path / "data", {}, processing_bundle=bundle)
    try:
        assert bundle.initialized is storage
        assert NodeTuning(SimpleNamespace(processing_bundle=bundle)).service is capability
    finally:
        storage.close()
        storage.close()
    assert bundle.stops == 1
    assert bundle.recoveries == 1


def test_bundle_initialization_failure_stops_owned_resources(tmp_path):
    class Bundle:
        previews = None

        def __init__(self):
            self.storage = None
            self.stops = 0
            self.storage_hooks = StorageHooks(self.initialize_storage, self.shutdown)

        def initialize_storage(self, storage):
            self.storage = storage
            raise RuntimeError("bundle initialization failed")

        def shutdown(self):
            self.stops += 1

    bundle = Bundle()
    with pytest.raises(RuntimeError, match="bundle initialization failed"):
        AstroPhotoRuntime.initialize(tmp_path / "data", {}, processing_bundle=bundle)
    assert bundle.stops == 1 and bundle.storage.operations.pool._shutdown
