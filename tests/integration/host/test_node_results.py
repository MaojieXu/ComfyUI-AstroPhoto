"""Exercise real temporary files and cache lifecycle semantics used by host nodes."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from types import SimpleNamespace
from unittest.mock import patch

import numpy
import pytest
from tests.support.nodes.canvas import build_node_reference_payload
from tests.support.nodes.service_parameter_trials import build_native_tensor_proxy, publish_native_record

from astrophoto.api.routes.node_preview import _render_node_preview
from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.core.errors.exceptions import AstroPhotoError
from astrophoto.schemas.node_preview import NodeResultRenderRequest
from astrophoto.services.nodes import results
from astrophoto.services.nodes.cache import (
    CanvasCacheNodeRecord,
    CanvasCacheSnapshotRecord,
    CanvasResultCache,
)
from astrophoto.services.nodes.preview.frames import PreparedWorkingImageRecord
from astrophoto.services.nodes.results import (
    AuthorizedSourceFile,
    PublishedResultMetadata,
)
from astrophoto.storage.media.reading import read_source_fingerprint
from astrophoto.storage.nodes.results import NodeWorkingFileStore


def build_cache_snapshot(
    target_canvas_name="M31",
    node_display_title="Stretch",
    previous_canvas_name=None,
    registered_node_type="Test",
):
    """Build one cache snapshot for a canvas and its single node."""
    return CanvasCacheSnapshotRecord(
        canvas=target_canvas_name,
        previous=previous_canvas_name,
        nodes=[
            CanvasCacheNodeRecord(
                name=node_display_title,
                id="1",
                type=registered_node_type,
            )
        ],
    )


@pytest.fixture
def canvas_result_cache(tmp_path, monkeypatch):
    """Provide an initialized cache with synthetic FITS inspection bytes.

    Args:
        tmp_path: Temporary library root owning cache directories.
        monkeypatch: Pytest fixture used to install FITS inspection stubs.
    """
    # These lifecycle tests publish byte strings instead of FITS images.
    monkeypatch.setattr(
        "astrophoto.services.nodes.results.inspect_preview_input",
        lambda input_filesystem_path: (
            PreparedWorkingImageRecord(input_filesystem_path, (1, 1), None),
            5,
        ),
    )
    initialized_result_cache = CanvasResultCache(
        tmp_path,
        RuntimeCacheSettings(cache_limit_bytes=12, minimum_free_bytes=0),
    )
    initialized_result_cache.start_canvas_cache(frozenset({"Test", "New"}))
    assert initialized_result_cache.sync_canvas_cache(build_cache_snapshot()).scope_canvas_identifier == 1
    yield initialized_result_cache
    initialized_result_cache.close_canvas_cache()
    assert not initialized_result_cache.cache_storage_root.exists()


def publish_cached_output(
    canvas_result_cache,
    published_output_bytes=b"one",
    result_publication_kind="output",
    target_canvas_identifier=1,
):
    """Publish one staged byte-string result through the public cache lifecycle.

    Args:
        canvas_result_cache: Cache service owning the result store.
        published_output_bytes: Byte payload to stage and publish.
        result_publication_kind: Output or preview publication kind.
        target_canvas_identifier: Canvas identifier receiving the result.

    Returns:
        Reference to the newly published output port.
    """
    result_node_store = canvas_result_cache.node_result_store
    with result_node_store.begin_result_stage(
        target_canvas_identifier,
        "1",
        result_publication_kind,
        published_output_bytes,
        len(published_output_bytes),
        registered_node_type="Test",
    ) as result_execution_session:
        staged_result_store = result_execution_session.staged_result_store
        staged_result_store.allocate_output_file_path("image", "images/file.fits").write_bytes(published_output_bytes)
        (staged_result_store.stage_directory_path / "scratch").touch()
    return result_execution_session.create_node_reference("image")


def test_native_display_sample_bounds_and_lease(canvas_result_cache):
    """Expose sample bounds for native tiles and reject stale or invalid views."""
    native_pixel_values = numpy.zeros((1, 3, 5, 3), numpy.float32)
    native_pixel_values[0, -1, -1] = [-0.2, 0.5, 1.3]
    native_pixel_values.flags.writeable = False
    result_node_store = canvas_result_cache.node_result_store
    native_tensor_proxy = build_native_tensor_proxy(native_pixel_values)

    def publish_unchanged_tensor():
        """Republish the same tensor object to isolate generation invalidation."""
        with result_node_store.open_native_image_writer(1, "1", "preview", "Test") as (_, publish_native_image):
            return publish_native_image("image", native_tensor_proxy, PublishedResultMetadata(), None)

    first_published_reference = publish_unchanged_tensor()
    render_source_identity = build_node_reference_payload(first_published_reference)

    def render_preview_request(pyramid_level_index, requested_viewport_values):
        """Validate and render one native preview request.

        Args:
            pyramid_level_index: Pyramid level requested by the host.
            requested_viewport_values: Viewport coordinates or dimensions.
        """
        preview_render_request = NodeResultRenderRequest.model_validate(
            dict(
                source=render_source_identity,
                mode="none",
                linked=True,
                level=pyramid_level_index,
                viewport=requested_viewport_values,
            )
        )
        return _render_node_preview(canvas_result_cache, preview_render_request)

    display_pixel_frame, preview_response_headers = render_preview_request(0, [4, 2, 1, 1])
    assert bytes(display_pixel_frame.packed_pixel_bytes) == bytes([0, 128, 255])
    numpy.testing.assert_array_equal(
        numpy.array(
            preview_response_headers["X-AstroPhoto-Sample"].split(","),
            numpy.float32,
        ),
        native_pixel_values[0, -1, -1],
    )
    reduced_pixel_frame, reduced_response_headers = render_preview_request(1, [2, 1, 1, 1])
    assert "X-AstroPhoto-Sample" not in reduced_response_headers
    assert reduced_pixel_frame.image_width_pixels == reduced_pixel_frame.image_height_pixels == 1
    with pytest.raises(AstroPhotoError):
        render_preview_request(1, [3, 1, 1, 1])
    for (
        pyramid_level_index,
        requested_viewport_values,
    ) in [(7, [0, 0, 1, 1]), (1, [2, 2])]:
        with pytest.raises(ValueError):
            render_preview_request(pyramid_level_index, requested_viewport_values)
    publish_unchanged_tensor()
    with pytest.raises(AstroPhotoError):
        render_preview_request(1, [2, 1, 1, 1])


def test_native_image_pins_generation_and_rejects_file_paths(
    canvas_result_cache,
):
    """Reject filesystem leases and stale observations for native tensors."""
    result_node_store = canvas_result_cache.node_result_store
    native_pixel_values = numpy.ones((1, 2, 3, 1), dtype=numpy.float32)
    native_tensor_stub = build_native_tensor_proxy(native_pixel_values)
    with result_node_store.open_native_image_writer(1, "1", "preview", "Test") as (_, publish_native_image):
        first_published_reference = publish_native_image(
            "image",
            native_tensor_stub,
            PublishedResultMetadata(),
            None,
        )
    assert (
        result_node_store.create_native_image_reference(
            1,
            "1",
            0,
            native_tensor_stub,
            is_formal_publication=False,
        )
        == first_published_reference
    )
    with pytest.raises(RuntimeError, match="Stale"):
        result_node_store.create_native_image_reference(
            1,
            "1",
            0,
            native_tensor_stub,
            is_formal_publication=True,
        )
    with (
        pytest.raises(ValueError, match="no file path"),
        result_node_store.acquire_result_path(first_published_reference, is_formal_lease=False),
    ):
        pytest.fail()
    with result_node_store.acquire_published_image(first_published_reference) as (published_matrix_frame, observed_publication_kind, _):
        result_node_store.preview_display_cache.store_cached_pixels(
            (first_published_reference.result_publication_generation,),
            numpy.zeros(10, dtype=numpy.uint8),
        )
        second_published_reference = publish_native_record(result_node_store, 1, "1", native_pixel_values.copy())
        assert result_node_store.preview_display_cache.used_display_bytes == 0
        assert published_matrix_frame.published_matrix_pixels.shape == (2, 3) and observed_publication_kind == "preview"
        assert second_published_reference.result_publication_generation > first_published_reference.result_publication_generation
        with pytest.raises(RuntimeError, match="Stale"), result_node_store.acquire_published_image(first_published_reference):
            pytest.fail()
    assert result_node_store.used_cache_bytes == 0


def test_private_run_and_multifile_failure(canvas_result_cache):
    """Clean staging failures and expire replaced leases after last reader."""
    result_node_store = canvas_result_cache.node_result_store
    node_cache_directory = canvas_result_cache.cache_storage_root / "M31" / "Stretch #1"
    assert not list(node_cache_directory.iterdir())
    first_published_reference = publish_cached_output(canvas_result_cache)
    with pytest.raises(ValueError, match="Missing"):
        with result_node_store.begin_result_stage(
            1,
            "1",
            "output",
            b"bad",
            5,
            registered_node_type="Test",
        ) as result_execution_session:
            staged_result_store = result_execution_session.staged_result_store
            staged_result_store.allocate_output_file_path("image", "image.fits").write_bytes(b"bad")
            staged_result_store.allocate_output_file_path("table", "stars.csv")
    assert not (node_cache_directory / "temp").exists()
    assert not list(node_cache_directory.rglob("scratch"))
    with result_node_store.acquire_result_path(first_published_reference) as leased_original_path:
        assert leased_original_path.read_bytes() == b"one"
        with result_node_store.begin_result_stage(
            1,
            "1",
            "output",
            b"two",
            6,
            registered_node_type="Test",
        ) as result_execution_session:
            staged_result_store = result_execution_session.staged_result_store
            staged_result_store.allocate_output_file_path("image", "image.fits").write_bytes(b"two")
            staged_result_store.allocate_output_file_path("table", "stars.csv").write_bytes(b"csv")
        assert leased_original_path.exists()
        with result_node_store.acquire_result_path(result_execution_session.create_node_reference("table")) as leased_table_path:
            assert leased_table_path.read_bytes() == b"csv"
    assert not leased_original_path.exists()
    assert result_node_store.used_cache_bytes == 6
    with pytest.raises(RuntimeError, match="Stale"):
        with result_node_store.acquire_result_path(first_published_reference):
            pytest.fail()


def test_rename_reopen_and_replace(canvas_result_cache):
    """Reopen renamed canvas directories and discard obsolete cache entries."""
    result_node_store = canvas_result_cache.node_result_store
    published_output_reference = publish_cached_output(canvas_result_cache)
    assert canvas_result_cache.sync_canvas_cache(build_cache_snapshot("M42", "Crop", "M31")).scope_canvas_identifier == 1
    with result_node_store.acquire_result_path(published_output_reference) as leased_node_path:
        assert leased_node_path.is_relative_to(canvas_result_cache.cache_storage_root / "M42" / "Crop #1")
    canvas_result_cache.sync_canvas_cache(build_cache_snapshot("M42", "Crop", registered_node_type="New"))
    assert not leased_node_path.exists()
    assert result_node_store.used_cache_bytes == 0
    canvas_result_cache.remove_canvas_cache("M42")
    assert canvas_result_cache.sync_canvas_cache(build_cache_snapshot("M42")).scope_canvas_identifier != 1
    with pytest.raises(RuntimeError, match="unavailable"):
        result_node_store.lookup_published_results(
            1,
            "1",
            b"one",
            registered_node_type="Test",
            is_formal_only_lookup=False,
        )


def test_scopes_fingerprints_and_lost_output(canvas_result_cache):
    """Invalidate cached fingerprints across scopes and missing files."""
    result_node_store = canvas_result_cache.node_result_store
    assert canvas_result_cache.sync_canvas_cache(build_cache_snapshot("M42")).scope_canvas_identifier == 2
    cached_fingerprint_value = result_node_store.calculate_input_fingerprint(
        1,
        "1",
        "output",
        "A",
        registered_node_type="Test",
    )
    published_output_reference = publish_cached_output(canvas_result_cache)
    assert (
        result_node_store.calculate_input_fingerprint(
            1,
            "1",
            "output",
            "A",
            registered_node_type="Test",
        )
        == cached_fingerprint_value
    )
    assert (
        result_node_store.calculate_input_fingerprint(
            2,
            "1",
            "output",
            "A",
            registered_node_type="Test",
        )
        != cached_fingerprint_value
    )
    with result_node_store.acquire_result_path(published_output_reference) as leased_result_path:
        leased_result_path.unlink()
    assert (
        result_node_store.calculate_input_fingerprint(
            1,
            "1",
            "output",
            "A",
            registered_node_type="Test",
        )
        != cached_fingerprint_value
    )
    assert (
        result_node_store.lookup_published_results(
            1,
            "1",
            b"one",
            registered_node_type="Test",
            is_formal_only_lookup=False,
        )
        is None
    )
    publish_cached_output(canvas_result_cache)
    result_node_store.calculate_input_fingerprint(
        1,
        "1",
        "output",
        "B",
        registered_node_type="Test",
    )
    assert (
        result_node_store.calculate_input_fingerprint(
            1,
            "1",
            "output",
            "A",
            registered_node_type="Test",
        )
        != cached_fingerprint_value
    )


def test_preview_isolation_and_budget(canvas_result_cache):
    """Keep previews isolated from outputs and enforce cache byte budgets."""
    result_node_store = canvas_result_cache.node_result_store
    preview_published_reference = publish_cached_output(canvas_result_cache, result_publication_kind="preview")
    preview_fingerprint_value = result_node_store.calculate_input_fingerprint(
        1,
        "1",
        "preview",
        "preview inputs",
        registered_node_type="Test",
    )
    assert result_node_store.lookup_published_results(
        1,
        "1",
        b"one",
        registered_node_type="Test",
        is_formal_only_lookup=False,
    ) == ("preview", (preview_published_reference,))
    with pytest.raises(RuntimeError, match="incompatible"):
        with result_node_store.acquire_result_path(preview_published_reference):
            pytest.fail()
    formal_published_reference = publish_cached_output(canvas_result_cache)
    assert result_node_store.lookup_published_results(
        1,
        "1",
        b"one",
        registered_node_type="Test",
        is_formal_only_lookup=False,
    ) == ("output", (formal_published_reference,))
    with result_node_store.acquire_result_path(preview_published_reference, is_formal_lease=False):
        with pytest.raises(OSError, match="Insufficient"):
            publish_cached_output(canvas_result_cache, b"1234567")
    with pytest.raises(OSError, match="Insufficient"):
        publish_cached_output(canvas_result_cache, b"1234567890")
    assert not list(canvas_result_cache.cache_storage_root.rglob("preview/*"))
    assert (
        result_node_store.calculate_input_fingerprint(
            1,
            "1",
            "preview",
            "preview inputs",
            registered_node_type="Test",
        )
        != preview_fingerprint_value
    )
    with pytest.raises(RuntimeError, match="Stale"):
        with result_node_store.acquire_published_image(preview_published_reference):
            pytest.fail("Replaced preview was observed")
    assert result_node_store.lookup_published_results(
        1,
        "1",
        b"one",
        registered_node_type="Test",
        is_formal_only_lookup=False,
    ) == ("output", (formal_published_reference,))
    assert result_node_store.used_cache_bytes == 3
    with pytest.raises(OSError, match="Insufficient"):
        with result_node_store.begin_result_stage(
            1,
            "1",
            "output",
            "big",
            1,
            registered_node_type="Test",
        ) as result_execution_session:
            result_execution_session.staged_result_store.allocate_output_file_path("image", "data").write_bytes(b"1234567890")
    assert result_node_store.used_cache_bytes == 3


def test_delete_while_writing(canvas_result_cache):
    """Wait for an active writer and cancel it when its canvas is removed."""
    result_node_store = canvas_result_cache.node_result_store
    with ThreadPoolExecutor(max_workers=1) as worker_thread_executor:
        with pytest.raises(RuntimeError, match="removed"):
            with result_node_store.begin_result_stage(
                1,
                "1",
                "output",
                None,
                1,
                registered_node_type="Test",
            ) as result_execution_session:
                result_execution_session.staged_result_store.allocate_output_file_path("image", "file").touch()
                cache_deletion_future = worker_thread_executor.submit(canvas_result_cache.remove_canvas_cache, "M31")
                assert result_execution_session.node_cancellation_event.wait(timeout=2)
                assert not cache_deletion_future.done()
        cache_deletion_future.result(timeout=2)
    assert not (canvas_result_cache.cache_storage_root / "M31").exists()


def test_free_space_and_path_boundary(canvas_result_cache, monkeypatch):
    """Reject insufficient free space and staging paths outside the cache."""
    result_node_store = canvas_result_cache.node_result_store
    monkeypatch.setattr(
        "astrophoto.services.nodes.results.disk_usage",
        lambda filesystem_usage_path: SimpleNamespace(free=1),
    )
    with pytest.raises(OSError, match="Insufficient"):
        publish_cached_output(canvas_result_cache)
    with pytest.raises(ValueError):
        with result_node_store.begin_result_stage(
            1,
            "1",
            "output",
            None,
            1,
            registered_node_type="Test",
        ) as result_execution_session:
            result_execution_session.staged_result_store.allocate_output_file_path("image", "../outside")
    assert not list(canvas_result_cache.cache_storage_root.rglob("temp"))


def test_working_cache_reuses_by_source_version_and_port(canvas_result_cache, monkeypatch):
    """Reuse converted working files by source version and output port."""
    result_node_store = canvas_result_cache.node_result_store
    result_node_store.runtime_cache_settings = RuntimeCacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    conversion_call_records = []

    def convert_working_file(source_filesystem_path, destination_filesystem_path):
        """Record one conversion and write a synthetic working payload.

        Args:
            source_filesystem_path: Published source file being converted.
            destination_filesystem_path: Temporary working file destination.
        """
        conversion_call_records.append((source_filesystem_path, destination_filesystem_path))
        destination_filesystem_path.write_bytes(b"working")

    monkeypatch.setattr(
        "astrophoto.services.nodes.results.convert_fits_working_file",
        convert_working_file,
    )
    with result_node_store.begin_result_stage(
        1,
        "1",
        "output",
        "multi",
        11,
        registered_node_type="Test",
    ) as result_execution_session:
        staged_result_store = result_execution_session.staged_result_store
        staged_result_store.allocate_output_file_path("image", "image.fits").write_bytes(b"source")
        staged_result_store.allocate_output_file_path("table", "table.fits").write_bytes(b"table")
    image_output_reference = result_execution_session.create_node_reference("image")
    table_output_reference = result_execution_session.create_node_reference("table")
    initial_used_cache_bytes = result_node_store.used_cache_bytes
    with result_node_store.acquire_working_frame(image_output_reference, is_formal_lease=False) as (working_filesystem_path, _, _):
        assert working_filesystem_path.read_bytes() == b"working"
        assert working_filesystem_path.is_relative_to(
            canvas_result_cache.cache_storage_root
            / "M31"
            / "Stretch #1"
            / "working"
            / str(image_output_reference.result_publication_generation)
        )
    assert result_node_store.used_cache_bytes == (initial_used_cache_bytes + len(b"working"))
    with result_node_store.acquire_working_frame(table_output_reference, is_formal_lease=False) as (working_filesystem_path, _, _):
        assert working_filesystem_path.read_bytes() == b"working"
    assert result_node_store.used_cache_bytes == (initial_used_cache_bytes + 2 * len(b"working"))
    assert len(conversion_call_records) == 2
    with result_node_store.acquire_working_frame(image_output_reference, is_formal_lease=False) as (working_filesystem_path, _, _):
        assert working_filesystem_path.read_bytes() == b"working"
    assert len(conversion_call_records) == 2
    replacement_output_reference = publish_cached_output(canvas_result_cache, b"next")
    assert not list(canvas_result_cache.cache_storage_root.rglob("working"))
    assert result_node_store.used_cache_bytes == len(b"next")
    with result_node_store.acquire_working_frame(replacement_output_reference, is_formal_lease=False) as (working_filesystem_path, _, _):
        assert working_filesystem_path.read_bytes() == b"working"
    assert len(conversion_call_records) == 3


def test_file_chain_pins_every_generation_and_uses_outer_member_metadata(canvas_result_cache):
    """Overlay only the requested member label and count, retaining leaf display data through replacement."""
    result_node_store = canvas_result_cache.node_result_store
    canvas_result_cache.sync_canvas_cache(
        CanvasCacheSnapshotRecord(
            canvas="M31",
            nodes=[
                CanvasCacheNodeRecord(name="Stretch", id="1", type="Test"),
                CanvasCacheNodeRecord(name="Middle", id="2", type="Test"),
                CanvasCacheNodeRecord(name="Outer", id="3", type="Test"),
            ],
        )
    )
    source_fits_path = canvas_result_cache.cache_storage_root.parent / "source.fits"
    source_fits_path.write_bytes(b"source")
    upstream_source_reference = AuthorizedSourceFile(source_fits_path, read_source_fingerprint(source_fits_path))
    expected_leaf_bounds = (0.0, 42.0)
    for canvas_node_id, publication_kind_name, member_display_name, member_frame_count in [
        ("1", "output", "leaf.fit", 1),
        ("2", "output", "middle.fit", 2),
        ("3", "preview", "outer.fit", 3),
    ]:
        _, (upstream_source_reference,) = result_node_store.publish_node_references(
            1,
            canvas_node_id,
            publication_kind_name,
            {"image": upstream_source_reference},
            {
                "image": PublishedResultMetadata(
                    member_frame_count=member_frame_count,
                    display_file_name=member_display_name,
                    display_value_bounds=expected_leaf_bounds if canvas_node_id == "1" else None,
                )
            },
            registered_node_type="Test",
        )
    with pytest.raises(RuntimeError, match="incompatible"), result_node_store.acquire_result_path(upstream_source_reference):
        pytest.fail("A preview cannot be used as a formal source")
    active_node_states = tuple(result_node_store.node_states_by_identifier.values())
    assert all(not active_node_state.active_user_count for active_node_state in active_node_states)
    with result_node_store.acquire_result_with_metadata(upstream_source_reference, is_formal_lease=False) as (
        leased_source_path,
        requested_publication_kind,
        merged_result_metadata,
    ):
        assert requested_publication_kind == "preview"
        assert merged_result_metadata == PublishedResultMetadata(
            member_frame_count=3, display_file_name="outer.fit", display_value_bounds=expected_leaf_bounds, is_unscaled_source=True
        )
        assert all(active_node_state.active_user_count == 1 for active_node_state in active_node_states)
        publish_cached_output(canvas_result_cache, b"new")
        assert leased_source_path.read_bytes() == b"source"
        with (
            pytest.raises(RuntimeError, match="Stale"),
            result_node_store.acquire_result_path(upstream_source_reference, is_formal_lease=False),
        ):
            pytest.fail("The old source chain was reused")
    assert all(not active_node_state.active_user_count for active_node_state in active_node_states)
    assert source_fits_path.read_bytes() == b"source"


def test_file_chain_rejects_cycles_without_pinning_readers(canvas_result_cache):
    """Reject a circular file reference before any node or version is pinned."""
    result_node_store = canvas_result_cache.node_result_store
    initial_source_reference = publish_cached_output(canvas_result_cache)
    node_cache_state = result_node_store.node_states_by_identifier[1, "1"]
    published_output_version = node_cache_state.current_versions_by_kind["output"]
    published_output_version.source_references_by_port["image"] = initial_source_reference
    with pytest.raises(RuntimeError, match="reference cycle"), result_node_store.acquire_result_path(initial_source_reference):
        pytest.fail("A cycle yielded a usable path")
    assert node_cache_state.active_user_count == published_output_version.active_reader_count == 0


def test_metadata_read_only_builds_defaults_for_missing_ports(canvas_result_cache):
    """Avoid constructing a fallback metadata object on a publication hit."""
    result_node_store = canvas_result_cache.node_result_store
    published_output_reference = publish_cached_output(canvas_result_cache)
    assert result_node_store.read_result_metadata(published_output_reference) == PublishedResultMetadata()
    _, (preview_result_reference,) = result_node_store.publish_node_references(
        1,
        "1",
        "preview",
        {"frame": published_output_reference},
        {"frame": PublishedResultMetadata(display_file_name="copy.fit")},
        registered_node_type="Test",
    )
    with patch.object(results, "PublishedResultMetadata", wraps=PublishedResultMetadata) as metadata_default_factory:
        assert result_node_store.read_result_metadata(preview_result_reference).display_file_name == "copy.fit"
        assert result_node_store.list_member_filenames(preview_result_reference) == ["copy.fit"]
        with result_node_store.acquire_result_with_metadata(preview_result_reference, is_formal_lease=False) as (
            _,
            _,
            leased_port_metadata,
        ):
            assert leased_port_metadata.display_file_name == "copy.fit"
    assert metadata_default_factory.call_count == 1


def test_working_cache_checks_source_identity_and_reference_chain(canvas_result_cache, monkeypatch):
    """Verify authorized source identity across an upstream reference chain."""
    result_node_store = canvas_result_cache.node_result_store
    result_node_store.runtime_cache_settings = RuntimeCacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    conversion_call_count = 0

    def copy_verified_source(source_filesystem_path, destination_filesystem_path):
        """Copy source bytes while counting working conversions.

        Args:
            source_filesystem_path: Authorized source file to copy.
            destination_filesystem_path: Temporary conversion destination.
        """
        nonlocal conversion_call_count
        conversion_call_count += 1
        destination_filesystem_path.write_bytes(source_filesystem_path.read_bytes())

    monkeypatch.setattr(
        "astrophoto.services.nodes.results.convert_fits_working_file",
        copy_verified_source,
    )
    assert (
        canvas_result_cache.sync_canvas_cache(
            CanvasCacheSnapshotRecord(
                canvas="M31",
                previous=None,
                nodes=[
                    CanvasCacheNodeRecord(name="Stretch", id="1", type="Test"),
                    CanvasCacheNodeRecord(name="Wrapper", id="2", type="Test"),
                ],
            )
        ).scope_canvas_identifier
        == 1
    )
    source_fits_path = canvas_result_cache.cache_storage_root.parent / "source.fits"
    source_fits_path.write_bytes(b"original")
    authorized_source_file = AuthorizedSourceFile(source_fits_path, read_source_fingerprint(source_fits_path))
    (
        source_publication_kind,
        source_result_references,
    ) = result_node_store.publish_node_references(
        1,
        "1",
        "output",
        {"image": authorized_source_file},
        {"image": PublishedResultMetadata()},
        registered_node_type="Test",
    )
    assert source_publication_kind == "output"
    (
        wrapper_publication_kind,
        wrapper_result_references,
    ) = result_node_store.publish_node_references(
        1,
        "2",
        "output",
        {"image": source_result_references[0]},
        {"image": PublishedResultMetadata()},
        registered_node_type="Test",
    )
    assert wrapper_publication_kind == "output"
    with result_node_store.acquire_working_frame(source_result_references[0], is_formal_lease=False) as (working_filesystem_path, _, _):
        assert working_filesystem_path.read_bytes() == b"original"
    with result_node_store.acquire_working_frame(wrapper_result_references[0], is_formal_lease=False) as (working_filesystem_path, _, _):
        assert working_filesystem_path.read_bytes() == b"original"
    assert conversion_call_count == 1
    source_fits_path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        with result_node_store.acquire_working_frame(wrapper_result_references[0], is_formal_lease=False):
            pytest.fail()
    assert not list(canvas_result_cache.cache_storage_root.rglob("working"))
    assert result_node_store.used_cache_bytes == 0


def test_working_cache_uses_leaf_kind_for_preview_reference(canvas_result_cache, monkeypatch):
    """Use the leaf publication kind when keying preview working files."""
    result_node_store = canvas_result_cache.node_result_store
    result_node_store.runtime_cache_settings = RuntimeCacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    conversion_source_paths = []

    def convert_preview_working_file(source_filesystem_path, destination_filesystem_path):
        """Record conversion source paths and write a working payload.

        Args:
            source_filesystem_path: Source path requested for display conversion.
            destination_filesystem_path: Temporary conversion destination.
        """
        conversion_source_paths.append(source_filesystem_path)
        destination_filesystem_path.write_bytes(b"working")

    monkeypatch.setattr(
        "astrophoto.services.nodes.results.convert_fits_working_file",
        convert_preview_working_file,
    )
    assert (
        canvas_result_cache.sync_canvas_cache(
            CanvasCacheSnapshotRecord(
                canvas="M31",
                previous=None,
                nodes=[
                    CanvasCacheNodeRecord(name="Stretch", id="1", type="Test"),
                    CanvasCacheNodeRecord(name="Preview", id="2", type="Test"),
                ],
            )
        ).scope_canvas_identifier
        == 1
    )
    output_result_reference = publish_cached_output(canvas_result_cache)
    (
        preview_publication_kind,
        preview_result_references,
    ) = result_node_store.publish_node_references(
        1,
        "2",
        "preview",
        {"image": output_result_reference},
        {"image": PublishedResultMetadata()},
        registered_node_type="Test",
    )
    assert preview_publication_kind == "preview"
    preview_result_reference = preview_result_references[0]
    with result_node_store.acquire_result_with_metadata(preview_result_reference, is_formal_lease=False) as (_, outer_publication_kind, _):
        assert outer_publication_kind == "preview"
    with result_node_store.acquire_working_frame(preview_result_reference, is_formal_lease=False) as (first_working_path, _, _):
        assert first_working_path.read_bytes() == b"working"
    expected_working_path = (
        canvas_result_cache.cache_storage_root
        / "M31"
        / "Stretch #1"
        / "working"
        / str(output_result_reference.result_publication_generation)
        / "image.fits"
    )
    assert expected_working_path.is_file()
    with result_node_store.acquire_working_frame(preview_result_reference, is_formal_lease=False) as (second_working_path, _, _):
        assert second_working_path == expected_working_path
    assert len(conversion_source_paths) == 1


def test_working_lease_survives_replacement_and_migration_cleans(canvas_result_cache, monkeypatch):
    """Retain an active working lease across replacement and canvas migration."""
    result_node_store = canvas_result_cache.node_result_store
    result_node_store.runtime_cache_settings = RuntimeCacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    monkeypatch.setattr(
        "astrophoto.services.nodes.results.convert_fits_working_file",
        lambda source_filesystem_path, destination_filesystem_path: destination_filesystem_path.write_bytes(b"working"),
    )
    initial_published_reference = publish_cached_output(canvas_result_cache, b"first")
    with result_node_store.acquire_working_frame(initial_published_reference, is_formal_lease=False) as (leased_working_path, _, _):
        replacement_published_reference = publish_cached_output(canvas_result_cache, b"second")
        assert leased_working_path.read_bytes() == b"working"
        assert result_node_store.used_cache_bytes == (len(b"first") + len(b"second") + len(b"working"))
    assert not leased_working_path.exists()
    assert result_node_store.used_cache_bytes == len(b"second")
    with result_node_store.acquire_working_frame(replacement_published_reference, is_formal_lease=False):
        pass
    assert canvas_result_cache.sync_canvas_cache(build_cache_snapshot("M42", "Moved", "M31")).scope_canvas_identifier == 1
    moved_working_path = (
        canvas_result_cache.cache_storage_root
        / "M42"
        / "Moved #1"
        / "working"
        / str(replacement_published_reference.result_publication_generation)
        / "image.fits"
    )
    assert moved_working_path.is_file()
    assert result_node_store.used_cache_bytes == (len(b"second") + len(b"working"))
    with ThreadPoolExecutor(max_workers=1) as worker_thread_executor:
        with result_node_store.acquire_working_frame(replacement_published_reference, is_formal_lease=False):
            canvas_deletion_future = worker_thread_executor.submit(canvas_result_cache.remove_canvas_cache, "M42")
            with result_node_store.state_condition_lock:
                assert result_node_store.state_condition_lock.wait_for(
                    lambda: (1, "1") not in result_node_store.node_states_by_identifier,
                    timeout=2,
                )
            assert not canvas_deletion_future.done()
        canvas_deletion_future.result(timeout=2)
    assert result_node_store.used_cache_bytes == 0
    assert not (canvas_result_cache.cache_storage_root / "M42").exists()


def test_working_budget_evicts_idle_entries_and_rejects_overflow(canvas_result_cache, monkeypatch):
    """Evict idle working files first and reject conversions above the budget."""
    result_node_store = canvas_result_cache.node_result_store
    result_node_store.runtime_cache_settings = RuntimeCacheSettings(cache_limit_bytes=11, minimum_free_bytes=0)
    with result_node_store.begin_result_stage(
        1,
        "1",
        "output",
        "multi",
        6,
        registered_node_type="Test",
    ) as result_execution_session:
        staged_result_store = result_execution_session.staged_result_store
        for output_port_name in ("a", "b"):
            staged_result_store.allocate_output_file_path(output_port_name, output_port_name + ".fits").write_bytes(b"one")
    source_output_reference = result_execution_session.create_node_reference("a")

    def convert_budgeted_file(source_filesystem_path, destination_filesystem_path):
        """Write a five-byte working payload for cache budget checks.

        Args:
            source_filesystem_path: Published source file being converted.
            destination_filesystem_path: Temporary conversion destination.
        """
        destination_filesystem_path.write_bytes(b"12345")

    monkeypatch.setattr(
        "astrophoto.services.nodes.results.convert_fits_working_file",
        convert_budgeted_file,
    )
    with result_node_store.acquire_working_frame(source_output_reference, is_formal_lease=False) as (working_filesystem_path, _, _):
        assert working_filesystem_path.read_bytes() == b"12345"
    assert not list(canvas_result_cache.cache_storage_root.rglob("temp"))
    assert result_node_store.used_cache_bytes == 11
    second_output_reference = result_execution_session.create_node_reference("b")
    with result_node_store.acquire_working_frame(second_output_reference) as (working_filesystem_path, _, _):
        assert working_filesystem_path.read_bytes() == b"12345"
    assert result_node_store.used_cache_bytes == 11
    working_file_paths = list((canvas_result_cache.cache_storage_root / "M31" / "Stretch #1" / "working").rglob("*.fits"))
    assert len(working_file_paths) == 1
    monkeypatch.setattr(
        "astrophoto.services.nodes.results.inspect_preview_input",
        lambda input_filesystem_path: (
            PreparedWorkingImageRecord(input_filesystem_path, (1, 1), None),
            6,
        ),
    )

    def raise_over_budget_conversion_error(*unused_conversion_arguments):
        """Fail if an over-budget conversion is attempted.

        Args:
            unused_conversion_arguments: Unused source and destination arguments.
        """
        raise AssertionError("Over-budget conversion started")

    monkeypatch.setattr(
        "astrophoto.services.nodes.results.convert_fits_working_file",
        raise_over_budget_conversion_error,
    )
    with pytest.raises(OSError, match="Insufficient"):
        with result_node_store.acquire_working_frame(source_output_reference, is_formal_lease=False):
            pytest.fail()
    assert result_node_store.used_cache_bytes == 6
    assert not list(canvas_result_cache.cache_storage_root.rglob("working"))
    assert not list(canvas_result_cache.cache_storage_root.rglob("temp"))


def test_working_computation_does_not_hold_cache_lock(canvas_result_cache, monkeypatch):
    """Release the cache condition while conversion computation is running."""
    result_node_store = canvas_result_cache.node_result_store
    result_node_store.runtime_cache_settings = RuntimeCacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    source_published_reference = publish_cached_output(canvas_result_cache, b"source")

    def convert_with_lock_probe(source_filesystem_path, destination_filesystem_path):
        """Probe the cache lock from another thread during conversion.

        Args:
            source_filesystem_path: Published source file being converted.
            destination_filesystem_path: Temporary conversion destination.
        """

        def probe_cache_lock():
            """Return whether the cache condition can be acquired immediately."""
            is_lock_acquired = result_node_store.state_condition_lock.acquire(timeout=1)
            if is_lock_acquired:
                result_node_store.state_condition_lock.release()
            return is_lock_acquired

        with ThreadPoolExecutor(max_workers=1) as lock_probe_executor:
            is_lock_available = lock_probe_executor.submit(probe_cache_lock).result(timeout=2)
        assert is_lock_available
        destination_filesystem_path.write_bytes(b"working")

    monkeypatch.setattr(
        "astrophoto.services.nodes.results.convert_fits_working_file",
        convert_with_lock_probe,
    )
    with result_node_store.acquire_working_frame(source_published_reference, is_formal_lease=False) as (working_filesystem_path, _, _):
        assert working_filesystem_path.read_bytes() == b"working"


def test_concurrent_conversion_publishes_one_file(canvas_result_cache, monkeypatch):
    """Publish a single shared conversion when two readers race."""
    result_node_store = canvas_result_cache.node_result_store
    result_node_store.runtime_cache_settings = RuntimeCacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    source_published_reference = publish_cached_output(canvas_result_cache, b"source")
    conversion_test_barrier = Barrier(2)
    disk_usage_report = SimpleNamespace(free=10)
    monkeypatch.setattr(
        "astrophoto.services.nodes.results.disk_usage",
        lambda filesystem_usage_path: disk_usage_report,
    )

    def convert_concurrent_file(source_filesystem_path, destination_filesystem_path):
        """Synchronize two conversions before publishing their staged bytes.

        Args:
            source_filesystem_path: Published source file being converted.
            destination_filesystem_path: Temporary conversion destination.
        """
        conversion_test_barrier.wait(timeout=5)
        destination_filesystem_path.write_bytes(b"ready")
        disk_usage_report.free = 0
        conversion_test_barrier.wait(timeout=5)

    def acquire_converted_working_path():
        """Lease one converted working file and return its filesystem path."""
        with result_node_store.acquire_working_frame(source_published_reference) as acquired_working_frame:
            return acquired_working_frame.working_filesystem_path

    monkeypatch.setattr(
        "astrophoto.services.nodes.results.convert_fits_working_file",
        convert_concurrent_file,
    )
    with ThreadPoolExecutor(max_workers=2) as conversion_thread_executor:
        conversion_future_records = [conversion_thread_executor.submit(acquire_converted_working_path) for _ in range(2)]
        first_working_path, second_working_path = (
            scheduled_conversion_future.result(timeout=10) for scheduled_conversion_future in conversion_future_records
        )
    assert first_working_path == second_working_path and first_working_path.read_bytes() == b"ready"
    assert result_node_store.used_cache_bytes == 11 and result_node_store._reserved_cache_bytes == 0
    assert not list(canvas_result_cache.cache_storage_root.rglob("temp"))


def test_cancel_conversion_releases_space_and_staging(canvas_result_cache, monkeypatch):
    """Release reservations and staging after conversion cancellation."""
    result_node_store = canvas_result_cache.node_result_store
    source_published_reference = publish_cached_output(canvas_result_cache)

    def raise_conversion_interruption():
        """Raise the cancellation signal used by the conversion callback."""
        raise InterruptedError("cancelled")

    monkeypatch.setattr(
        "astrophoto.services.nodes.results.convert_fits_working_file",
        lambda source_filesystem_path, destination_filesystem_path: destination_filesystem_path.write_bytes(b"part"),
    )
    with (
        pytest.raises(InterruptedError, match="cancelled"),
        result_node_store.acquire_working_frame(
            source_published_reference,
            execution_interrupt_callback=raise_conversion_interruption,
        ),
    ):
        pytest.fail()
    assert result_node_store.used_cache_bytes == 3 and result_node_store._reserved_cache_bytes == 0
    assert not list(canvas_result_cache.cache_storage_root.rglob("working"))
    assert not list(canvas_result_cache.cache_storage_root.rglob("temp"))


def test_concurrent_staging_survives_early_cleanup(canvas_result_cache, monkeypatch):
    """Keep a shared staged conversion alive until all readers finish."""
    result_node_store = canvas_result_cache.node_result_store
    result_node_store.runtime_cache_settings = RuntimeCacheSettings(cache_limit_bytes=128, minimum_free_bytes=0)
    source_published_reference = publish_cached_output(canvas_result_cache, b"source")
    conversion_paused_event = Event()
    conversion_resume_event = Event()

    def convert_paused_file(source_filesystem_path, destination_filesystem_path):
        """Pause the first conversion until another reader joins it.

        Args:
            source_filesystem_path: Published source file being converted.
            destination_filesystem_path: Temporary conversion destination.
        """
        if not conversion_paused_event.is_set():
            conversion_paused_event.set()
            assert conversion_resume_event.wait(timeout=5)
        destination_filesystem_path.write_bytes(b"ready")

    def read_converted_working_bytes():
        """Lease the converted working file and return its bytes."""
        with result_node_store.acquire_working_frame(source_published_reference) as acquired_working_frame:
            return acquired_working_frame.working_filesystem_path.read_bytes()

    monkeypatch.setattr(
        "astrophoto.services.nodes.results.convert_fits_working_file",
        convert_paused_file,
    )
    with ThreadPoolExecutor(max_workers=1) as staging_thread_executor:
        first_reader_future = staging_thread_executor.submit(read_converted_working_bytes)
        assert conversion_paused_event.wait(timeout=5)
        try:
            assert read_converted_working_bytes() == b"ready"
        finally:
            conversion_resume_event.set()
        assert first_reader_future.result(timeout=5) == b"ready"
    assert not list(canvas_result_cache.cache_storage_root.rglob("temp"))


def test_stage_cleanup_failure_releases_reader(canvas_result_cache, monkeypatch):
    """Release the reader and reservation even when stage cleanup raises."""
    result_node_store = canvas_result_cache.node_result_store
    source_published_reference = publish_cached_output(canvas_result_cache)
    normal_cleanup_callback = NodeWorkingFileStore.remove_working_stage

    def remove_failing_working_stage(node_working_store, stage_filesystem_path):
        """Run cleanup and then raise a permission error for rollback testing.

        Args:
            node_working_store: Working file store whose stage is removed.
            stage_filesystem_path: Staged file path to clean up.
        """
        normal_cleanup_callback(node_working_store, stage_filesystem_path)
        raise PermissionError("busy stage")

    monkeypatch.setattr(
        NodeWorkingFileStore,
        "remove_working_stage",
        remove_failing_working_stage,
    )
    monkeypatch.setattr(
        "astrophoto.services.nodes.results.convert_fits_working_file",
        lambda source_filesystem_path, destination_filesystem_path: destination_filesystem_path.write_bytes(b"ready"),
    )
    with (
        pytest.raises(PermissionError, match="busy stage"),
        result_node_store.acquire_working_frame(source_published_reference, is_formal_lease=False),
    ):
        pytest.fail()
    publish_cached_output(canvas_result_cache, b"next")
    assert result_node_store.used_cache_bytes == 4 and result_node_store._reserved_cache_bytes == 0
    assert not list(canvas_result_cache.cache_storage_root.rglob("working"))
