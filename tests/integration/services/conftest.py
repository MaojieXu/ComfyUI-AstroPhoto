"""Share a deterministic operation queue and library fixtures across service tests."""

from contextlib import contextmanager

import pytest

from astrophoto.core.config.system import RuntimeMediaSettings
from astrophoto.services.assets.service import AssetLibraryService
from astrophoto.services.assets.tokens import AssetTokenManager
from astrophoto.services.media import MediaLibraryService, decoding
from astrophoto.storage.library.layout import LibraryStorageLayout
from astrophoto.storage.library.runtime import LibraryServiceBinding
from astrophoto.storage.media import ManagedMediaPaths


@pytest.fixture
def managed_media_paths(tmp_path):
    """Create managed media paths inside the isolated test library.

    Args:
        tmp_path: Per-test working directory.
    """
    library_storage_root = tmp_path / ".astrophoto"
    library_storage_root.mkdir()
    return ManagedMediaPaths(LibraryStorageLayout(library_storage_root))


@pytest.fixture
def asset_record_service(isolated_transaction_manager, managed_media_paths):
    """Bind asset metadata to the same storage and database as media operations."""
    return AssetLibraryService(
        isolated_transaction_manager,
        AssetTokenManager("asset-service-test", isolated_transaction_manager.library_instance_id),
        managed_media_paths,
    )


class InlineMediaRunner:
    """Hold queued work until the test chooses its execution boundary."""

    def __init__(self, database_transaction_manager, media_runtime_settings):
        """Capture operation callbacks without starting background workers.

        Args:
            database_transaction_manager: Isolated library transaction manager.
            media_runtime_settings: Limits in effect when the runner starts.
        """
        self.media_runtime_settings = media_runtime_settings
        self.database_transaction_manager = database_transaction_manager
        self.media_jobs_by_id = {}

    @contextmanager
    def acquire_library_binding(self):
        """Yield a binding to the test library for the worker."""
        yield LibraryServiceBinding(self.database_transaction_manager.library_instance_id, object())

    def submit_media_operation(self, media_operation_id, media_work_callback):
        """Store an admitted job for deterministic execution."""
        self.media_jobs_by_id[media_operation_id] = media_work_callback

    def request_operation_cancel(self, _media_operation_id):
        """Let tests exercise the durable cancellation flag."""
        return True


@pytest.fixture
def media_runtime_factory(isolated_transaction_manager, asset_record_service, managed_media_paths):
    """Provide independent runtime and worker pairs for media tests.

    Args:
        isolated_transaction_manager: Isolated database provider.
        asset_record_service: Service sharing that database.
        managed_media_paths: Managed storage for the test library.
    """

    def create_media_runtime(media_runtime_settings=None):
        """Construct the runtime with optional test limits.

        Args:
            media_runtime_settings: Budget override for this runtime.
        """
        media_runtime_settings = media_runtime_settings or RuntimeMediaSettings()
        media_operation_runner = InlineMediaRunner(isolated_transaction_manager, media_runtime_settings)
        library_media_runtime = MediaLibraryService(
            database_transaction_manager=isolated_transaction_manager,
            asset_record_service=asset_record_service,
            managed_media_paths=managed_media_paths,
            media_operation_runner=media_operation_runner,
            media_runtime_settings=media_runtime_settings,
            application_runtime_id="asset-service-test",
        )
        return library_media_runtime, media_operation_runner

    return create_media_runtime


def probe_fixture_fits(_source_file_path, _source_media_type, *, original_file_name=None):
    """Describe a small FITS fixture without invoking a real decoder.

    Args:
        _source_file_path: Placeholder path supplied by the importer.
        _source_media_type: Requested asset category.
        original_file_name: Optional browser file name.
    """
    source_image_facts = decoding.MediaProbeFactsRecord(
        media_file_format="fits",
        media_file_size_bytes=12,
        image_width_pixels=2,
        image_height_pixels=2,
        image_channel_count=1,
        pixel_value_representation="mono",
        sample_bit_depth=16,
        sample_data_type="int16",
        media_format_properties={"hdu_count": 1},
    )
    return decoding.MediaProbeResult(
        import_media_action="copy",
        source_file_format="fits",
        internal_file_format="fits",
        pixel_value_representation="mono",
        source_sample_bit_depth=16,
        pixel_linearity_mode="unknown",
        media_format_properties=source_image_facts.media_format_properties,
        estimated_output_bytes=source_image_facts.media_file_size_bytes,
        probe_warning_codes=(),
        probe_blocker_codes=(),
        media_probe_facts=source_image_facts,
    )


@pytest.fixture
def fixture_fits_probe(monkeypatch):
    """Substitute predictable FITS metadata only for tests requesting this fixture."""
    monkeypatch.setattr(decoding, "probe_media_input", probe_fixture_fits)
