"""Exercise frame demand, FITS geometry, and published metadata through execution."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from astropy.io import fits
from numpy.typing import NDArray

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.host.nodes.views import build_execution_receipt
from astrophoto.nodes import (
    Batch,
    Input,
    NodeContext,
    NodeDefinition,
    Output,
    Parameter,
    Preview,
    RectSelector,
    Region,
    RegionsSelector,
    SoftwareBundle,
    Text,
    Toggle,
    register,
)
from astrophoto.nodes.context import RegionReport
from astrophoto.services.nodes.execution import run_node_operation
from astrophoto.services.nodes.preview.frames import open_fits_image
from astrophoto.services.nodes.results import (
    AuthorizedSourceFile,
    NodeResultStore,
    PublishedNodeReference,
    PublishedResultMetadata,
)
from astrophoto.storage.media.reading import read_source_fingerprint

NODE_IMAGE_LABEL = Text("Image", "图像")
FRAME_SEQUENCE_OUTPUT = Output.sequence("frames", label=NODE_IMAGE_LABEL, members=3, display_range=(0.0, 10.0))
IMAGE_SOURCE_INPUT = Input.image("image", label=NODE_IMAGE_LABEL)
RESULT_IMAGE_OUTPUT = Output.image("result", label=NODE_IMAGE_LABEL)
RECT_GEOMETRY_PARAMETER = Parameter.rect("rect", label=NODE_IMAGE_LABEL, relative_to=IMAGE_SOURCE_INPUT)
POINTS_GEOMETRY_PARAMETER = Parameter.points("points", label=NODE_IMAGE_LABEL, relative_to=IMAGE_SOURCE_INPUT)
AUTOMATIC_FILTER_PARAMETER = Parameter.boolean("automatic", label=NODE_IMAGE_LABEL, default=True)
REGIONS_SELECTION_PARAMETER = Parameter.regions("regions", label=NODE_IMAGE_LABEL, relative_to=IMAGE_SOURCE_INPUT)
read_fits_pixels_callback: Callable[[Path], NDArray[np.float32]] = fits.getdata
write_fits_pixels_callback: Callable[..., None] = fits.writeto


def generate_preview_frames(execution_node_context: NodeContext) -> None:
    """Write three synthetic top-down frames with distinct constant values.

    Args:
        execution_node_context: Node execution context receiving staged outputs.
    """
    for frame_ordinal_index in range(FRAME_SEQUENCE_OUTPUT.members):
        frame_pixel_values = np.full((7, 9), frame_ordinal_index, dtype=np.float32)
        write_fits_pixels_callback(
            execution_node_context.output_path(FRAME_SEQUENCE_OUTPUT, frame_ordinal_index),
            frame_pixel_values,
        )


@pytest.fixture
def node_geometry_fixture(tmp_path: Path):
    """Build registered source, batch copy, and crop nodes on real directories.

    Args:
        tmp_path: Temporary directory owning node cache directories.
    """
    backend_call_ordinals: list[int] = []
    rectangle_selection_records = []

    def copy_frame_pixels(execution_node_context: NodeContext) -> None:
        """Copy one input frame while recording its first pixel sample.

        Args:
            execution_node_context: Node execution context carrying input pixels.
        """
        source_pixel_values = read_fits_pixels_callback(execution_node_context[IMAGE_SOURCE_INPUT])
        backend_call_ordinals.append(int(source_pixel_values[0, 0]))
        write_fits_pixels_callback(
            execution_node_context.output_path(RESULT_IMAGE_OUTPUT),
            source_pixel_values,
        )

    def crop_frame_pixels(execution_node_context: NodeContext) -> None:
        """Record crop selections and apply an optional rectangle crop.

        Args:
            execution_node_context: Node execution context carrying crop parameters.
        """
        source_pixel_values = read_fits_pixels_callback(execution_node_context[IMAGE_SOURCE_INPUT])
        selected_rectangle_bounds = execution_node_context[RECT_GEOMETRY_PARAMETER]
        rectangle_selection_records.append(
            (
                selected_rectangle_bounds,
                execution_node_context[POINTS_GEOMETRY_PARAMETER],
                execution_node_context.input_sizes[IMAGE_SOURCE_INPUT],
            )
        )
        if selected_rectangle_bounds is not None:
            (
                rectangle_left_pixels,
                rectangle_top_pixels,
                rectangle_width_pixels,
                rectangle_height_pixels,
            ) = selected_rectangle_bounds
            source_pixel_values = source_pixel_values[
                rectangle_top_pixels : rectangle_top_pixels + rectangle_height_pixels,
                rectangle_left_pixels : rectangle_left_pixels + rectangle_width_pixels,
            ]
        write_fits_pixels_callback(
            execution_node_context.output_path(RESULT_IMAGE_OUTPUT),
            source_pixel_values,
        )

    shared_preview_component = Preview(IMAGE_SOURCE_INPUT, RESULT_IMAGE_OUTPUT)
    (
        source_node_registration,
        _,
        batch_node_registration,
        crop_node_registration,
    ) = register(
        SoftwareBundle(
            "test",
            NODE_IMAGE_LABEL,
            NODE_IMAGE_LABEL,
            (
                NodeDefinition(
                    "Source",
                    NODE_IMAGE_LABEL,
                    (FRAME_SEQUENCE_OUTPUT,),
                    generate_preview_frames,
                ),
                NodeDefinition(
                    "Copy",
                    NODE_IMAGE_LABEL,
                    (RESULT_IMAGE_OUTPUT,),
                    copy_frame_pixels,
                    inputs=(IMAGE_SOURCE_INPUT,),
                    execution=Batch(IMAGE_SOURCE_INPUT),
                ),
                NodeDefinition(
                    "Crop",
                    NODE_IMAGE_LABEL,
                    (RESULT_IMAGE_OUTPUT,),
                    crop_frame_pixels,
                    inputs=(IMAGE_SOURCE_INPUT,),
                    parameters=(
                        RECT_GEOMETRY_PARAMETER,
                        POINTS_GEOMETRY_PARAMETER,
                    ),
                    components=(
                        shared_preview_component,
                        RectSelector(
                            shared_preview_component,
                            RECT_GEOMETRY_PARAMETER,
                            RESULT_IMAGE_OUTPUT,
                        ),
                    ),
                ),
            ),
        )
    )
    node_result_store = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    for canvas_node_identifier, current_node_registration in (
        ("1", source_node_registration),
        ("2", batch_node_registration),
        ("3", batch_node_registration),
        ("4", crop_node_registration),
    ):
        node_cache_directory = tmp_path / canvas_node_identifier
        node_cache_directory.mkdir()
        node_result_store.attach_node_cache(
            1,
            canvas_node_identifier,
            node_cache_directory,
            current_node_registration.node.node_id,
        )
    return (
        node_result_store,
        source_node_registration,
        batch_node_registration,
        crop_node_registration,
        backend_call_ordinals,
        rectangle_selection_records,
    )


@pytest.mark.parametrize("is_preview_execution", [False, True])
@pytest.mark.parametrize(
    "source_pixel_dtype,source_sample_value,expected_normalized_value",
    [
        (np.uint16, 32768, 32768 / 65535),
        (np.uint8, 128, 128 / 255),
    ],
)
def test_unsigned_fits_samples_enter_nodes_as_float32(
    node_geometry_fixture,
    tmp_path,
    is_preview_execution,
    source_pixel_dtype,
    source_sample_value,
    expected_normalized_value,
):
    """Normalize unsigned FITS samples once and preserve cache identity."""
    (
        node_result_store,
        source_node_registration,
        _,
        crop_node_registration,
        _,
        _,
    ) = node_geometry_fixture
    unsigned_fits_path = tmp_path / "unsigned.fits"
    write_fits_pixels_callback(
        unsigned_fits_path,
        np.full((8, 8), source_sample_value, dtype=source_pixel_dtype),
    )
    original_fits_bytes = unsigned_fits_path.read_bytes()
    _, published_source_references = node_result_store.publish_node_references(
        1,
        "1",
        "output",
        {
            "image": AuthorizedSourceFile(
                unsigned_fits_path,
                read_source_fingerprint(unsigned_fits_path),
            )
        },
        {},
        registered_node_type=source_node_registration.node.node_id,
    )
    observed_normalized_values = []

    def copy_normalized_frame(execution_node_context: NodeContext) -> None:
        """Verify normalized input metadata and values before copying.

        Args:
            execution_node_context: Node execution context carrying normalized pixels.
        """
        assert execution_node_context.input_ranges[IMAGE_SOURCE_INPUT] == (
            0.0,
            1.0,
        )
        assert execution_node_context.input_sizes[IMAGE_SOURCE_INPUT] == (8, 8)
        normalized_pixel_values = read_fits_pixels_callback(execution_node_context[IMAGE_SOURCE_INPUT])
        assert normalized_pixel_values.dtype.kind == "f" and normalized_pixel_values.dtype.itemsize == 4
        np.testing.assert_allclose(normalized_pixel_values, expected_normalized_value, rtol=1e-6)
        observed_normalized_values.append(normalized_pixel_values)
        write_fits_pixels_callback(
            execution_node_context.output_path(RESULT_IMAGE_OUTPUT),
            normalized_pixel_values,
        )

    registered_copy_node = replace(
        crop_node_registration,
        node=replace(crop_node_registration.node, backend=copy_normalized_frame),
    )
    upstream_result_reference = published_source_references[0]
    for canvas_node_identifier in ("4", "5", "6"):
        if canvas_node_identifier != "4":
            node_cache_root = tmp_path / canvas_node_identifier
            node_cache_root.mkdir()
            node_result_store.attach_node_cache(
                1,
                canvas_node_identifier,
                node_cache_root,
                registered_copy_node.node.node_id,
            )
        supplied_parameter_values = {
            "image": (upstream_result_reference if canvas_node_identifier == "6" else published_source_references[0])
        }
        published_execution_result = run_node_operation(
            registered_copy_node,
            node_result_store,
            1,
            canvas_node_identifier,
            supplied_parameter_values,
            is_preview_execution,
        )
        if canvas_node_identifier == "4":
            upstream_result_reference = published_execution_result.execution_result_references[0]
    np.testing.assert_array_equal(observed_normalized_values[0], observed_normalized_values[1])
    np.testing.assert_array_equal(observed_normalized_values[0], observed_normalized_values[2])
    for observed_normalized_value in observed_normalized_values:
        np.testing.assert_allclose(observed_normalized_value, expected_normalized_value, rtol=1e-6)
    assert unsigned_fits_path.read_bytes() == original_fits_bytes


def test_node_output_with_integer_sample_dtype_is_rejected(
    node_geometry_fixture,
):
    """Reject staged node output that is not unscaled float32 FITS."""
    (
        node_result_store,
        source_node_registration,
        _,
        _,
        _,
        _,
    ) = node_geometry_fixture

    def write_integer_frame(execution_node_context: NodeContext) -> None:
        """Write uint16 frames to exercise staged output validation.

        Args:
            execution_node_context: Node execution context receiving staged outputs.
        """
        for frame_ordinal_index in range(FRAME_SEQUENCE_OUTPUT.members):
            write_fits_pixels_callback(
                execution_node_context.output_path(FRAME_SEQUENCE_OUTPUT, frame_ordinal_index),
                np.ones((4, 4), dtype=np.uint16),
            )

    integer_output_registration = replace(
        source_node_registration,
        node=replace(source_node_registration.node, backend=write_integer_frame),
    )
    with pytest.raises(ValueError, match="float32"):
        run_node_operation(
            integer_output_registration,
            node_result_store,
            1,
            "1",
            {},
            False,
        )


def test_batch_cancel_stops_before_emitting_next_frame(node_geometry_fixture):
    """Abort a batch before computing another frame and release reservations."""
    (
        node_result_store,
        source_node_registration,
        batch_node_registration,
        _,
        backend_call_ordinals,
        _,
    ) = node_geometry_fixture
    generated_source_publication = run_node_operation(
        source_node_registration,
        node_result_store,
        1,
        "1",
        {},
        False,
    )

    def check_batch_cancellation():
        """Raise cancellation once any frame has already been computed."""
        if backend_call_ordinals:
            raise InterruptedError("Cancelled")

    with pytest.raises(InterruptedError, match="Cancelled"):
        run_node_operation(
            batch_node_registration,
            node_result_store,
            1,
            "2",
            {"image": generated_source_publication.execution_result_references},
            True,
            execution_interrupt_callback=check_batch_cancellation,
        )
    assert backend_call_ordinals == [0]
    assert not node_result_store.node_states_by_identifier[1, "2"].current_versions_by_kind
    assert node_result_store._reserved_cache_bytes == 0


def test_trial_batch_preserves_sparse_suffix_across_two_nodes(
    node_geometry_fixture,
):
    """Preserve sparse sequence suffix references through downstream nodes."""
    (
        node_result_store,
        source_node_registration,
        batch_node_registration,
        _,
        backend_call_ordinals,
        _,
    ) = node_geometry_fixture
    generated_sequence_publication = run_node_operation(
        source_node_registration,
        node_result_store,
        1,
        "1",
        {"astrophoto_frame": 2},
        True,
    )
    assert tuple(
        sequence_result_reference.output_port_identifier
        for sequence_result_reference in generated_sequence_publication.execution_result_references
    ) == ("frames.0", "frames.1", "frames.2")
    assert node_result_store.read_result_metadata(
        generated_sequence_publication.execution_result_references[2]
    ).original_pixel_dimensions == (9, 7)

    first_node_publication = run_node_operation(
        batch_node_registration,
        node_result_store,
        1,
        "2",
        {
            "image": generated_sequence_publication.execution_result_references,
            "astrophoto_frame": 2,
        },
        True,
    )
    second_node_publication = run_node_operation(
        batch_node_registration,
        node_result_store,
        1,
        "3",
        {
            "image": first_node_publication.execution_result_references,
            "astrophoto_frame": 2,
        },
        True,
    )
    assert backend_call_ordinals == [2, 2]
    assert (
        tuple(
            sequence_result_reference.output_port_identifier
            for sequence_result_reference in first_node_publication.execution_result_references
        )
        == tuple(
            sequence_result_reference.output_port_identifier
            for sequence_result_reference in second_node_publication.execution_result_references
        )
        == ("result.2",)
    )
    observed_result_reference = second_node_publication.execution_result_references[0]
    with node_result_store.acquire_published_image(observed_result_reference) as (_, observed_publication_kind, _):
        assert observed_publication_kind == "preview"
    assert node_result_store.read_result_metadata(observed_result_reference) == PublishedResultMetadata(
        original_pixel_dimensions=(9, 7),
        display_value_bounds=(0.0, 10.0),
        member_frame_count=3,
    )
    missing_member_reference = PublishedNodeReference(
        1,
        "3",
        observed_result_reference.result_publication_generation,
        "result.0",
    )
    with pytest.raises(KeyError):
        with node_result_store.acquire_published_image(missing_member_reference):
            pytest.fail("Missing sequence member was observed")
    with pytest.raises(ValueError, match="unavailable"):
        run_node_operation(
            batch_node_registration,
            node_result_store,
            1,
            "3",
            {
                "image": first_node_publication.execution_result_references,
                "astrophoto_frame": 0,
            },
            True,
        )

    all_frame_publication = run_node_operation(
        batch_node_registration,
        node_result_store,
        1,
        "2",
        {
            "image": generated_sequence_publication.execution_result_references,
            "astrophoto_frame": -1,
        },
        True,
    )
    assert backend_call_ordinals == [2, 2, 0, 1, 2]
    assert tuple(
        frame_result_reference.output_port_identifier for frame_result_reference in all_frame_publication.execution_result_references
    ) == ("result.0", "result.1", "result.2")
    stale_member_reference = PublishedNodeReference(
        1,
        "2",
        first_node_publication.execution_result_references[0].result_publication_generation,
        "result.2",
    )
    with pytest.raises(RuntimeError, match="Stale"):
        with node_result_store.acquire_published_image(stale_member_reference):
            pytest.fail("Stale sequence member was observed")


def test_selected_trial_frame_reuses_complete_formal_batch_chain(
    node_geometry_fixture,
):
    """Reuse matching formal batch references for selected trial frames."""
    (
        node_result_store,
        source_node_registration,
        batch_node_registration,
        _,
        backend_call_ordinals,
        _,
    ) = node_geometry_fixture
    generated_source_publication = run_node_operation(
        source_node_registration,
        node_result_store,
        1,
        "1",
        {},
        False,
    )
    formal_first_publication = run_node_operation(
        batch_node_registration,
        node_result_store,
        1,
        "2",
        {"image": generated_source_publication.execution_result_references},
        False,
    )
    formal_second_publication = run_node_operation(
        batch_node_registration,
        node_result_store,
        1,
        "3",
        {"image": formal_first_publication.execution_result_references},
        False,
    )
    trial_source_publication = run_node_operation(
        source_node_registration,
        node_result_store,
        1,
        "1",
        {"astrophoto_frame": 2},
        True,
    )
    trial_first_publication = run_node_operation(
        batch_node_registration,
        node_result_store,
        1,
        "2",
        {
            "image": trial_source_publication.execution_result_references,
            "astrophoto_frame": 2,
        },
        True,
    )
    trial_second_publication = run_node_operation(
        batch_node_registration,
        node_result_store,
        1,
        "3",
        {
            "image": trial_first_publication.execution_result_references,
            "astrophoto_frame": 2,
        },
        True,
    )
    assert trial_first_publication == formal_first_publication
    assert trial_second_publication == formal_second_publication
    assert backend_call_ordinals == [0, 1, 2, 0, 1, 2]


def test_odd_fits_geometry_preserves_crop_metadata(node_geometry_fixture):
    """Record crop geometry and metadata while retaining odd FITS dimensions."""
    (
        node_result_store,
        source_node_registration,
        _,
        crop_node_registration,
        _,
        rectangle_selection_records,
    ) = node_geometry_fixture
    generated_source_publication = run_node_operation(
        source_node_registration,
        node_result_store,
        1,
        "1",
        {},
        False,
    )
    supplied_parameter_values = {
        "image": generated_source_publication.execution_result_references[0],
        "rect": "[3,2,4,3]",
        "points": "[[0,0],[8,6]]",
    }
    trial_crop_publication = run_node_operation(
        crop_node_registration,
        node_result_store,
        1,
        "4",
        supplied_parameter_values,
        True,
    )
    assert rectangle_selection_records == [((3, 2, 4, 3), ((0, 0), (8, 6)), (9, 7))]
    trial_result_metadata = node_result_store.read_result_metadata(trial_crop_publication.execution_result_references[0])
    assert trial_result_metadata == PublishedResultMetadata(
        original_pixel_dimensions=(4, 3),
        display_value_bounds=(0.0, 10.0),
        output_placement_rect=(3, 2, 4, 3),
        member_frame_count=1,
    )
    with node_result_store.acquire_result_path(
        trial_crop_publication.execution_result_references[0],
        is_formal_lease=False,
    ) as leased_result_path:
        with open_fits_image(leased_result_path) as opened_fits_image_hdu:
            assert (
                opened_fits_image_hdu.shape[-1],
                opened_fits_image_hdu.shape[-2],
            ) == (4, 3)

    with pytest.raises(ValueError, match="outside"):
        run_node_operation(
            crop_node_registration,
            node_result_store,
            1,
            "4",
            {**supplied_parameter_values, "rect": "[8,0,2,1]"},
            True,
        )
    with pytest.raises(ValueError, match="outside"):
        run_node_operation(
            crop_node_registration,
            node_result_store,
            1,
            "4",
            {**supplied_parameter_values, "points": "[[9,6]]"},
            True,
        )
    assert (
        run_node_operation(
            crop_node_registration,
            node_result_store,
            1,
            "4",
            supplied_parameter_values,
            True,
        )
        == trial_crop_publication
    )
    formal_crop_publication = run_node_operation(
        crop_node_registration,
        node_result_store,
        1,
        "4",
        supplied_parameter_values,
        False,
    )
    assert len(rectangle_selection_records) == 2 and rectangle_selection_records[0] == rectangle_selection_records[1]
    assert node_result_store.read_result_metadata(formal_crop_publication.execution_result_references[0]) == trial_result_metadata


def test_regions_preserve_input_selection_and_single_frame_report(node_geometry_fixture, tmp_path):
    """Keep input-grid selections and report diagnostics only on single frames."""
    (
        node_result_store,
        source_node_registration,
        _,
        _,
        _,
        _,
    ) = node_geometry_fixture
    generated_source_publication = run_node_operation(
        source_node_registration,
        node_result_store,
        1,
        "1",
        {},
        False,
    )
    observed_region_selections = []

    region_report_records = [
        RegionReport(
            index=0,
            total=6,
            valid=[5],
            levels=[1.0],
            dispersion=[0.2],
            residual_sigma=[1.4],
            accepted=[True],
            reason="accepted",
        ),
        RegionReport(
            index=1,
            total=0,
            valid=[0],
            levels=[None],
            dispersion=[None],
            residual_sigma=[None],
            accepted=[False],
            reason="disabled",
        ),
    ]

    def select_region_frame(execution_node_context: NodeContext) -> None:
        """Record region input parsing and attach synthetic region reports.

        Args:
            execution_node_context: Node execution context carrying region inputs.
        """
        frame_pixel_values = read_fits_pixels_callback(execution_node_context[IMAGE_SOURCE_INPUT])
        observed_region_selections.append(
            (
                execution_node_context[REGIONS_SELECTION_PARAMETER],
                execution_node_context.input_sizes[IMAGE_SOURCE_INPUT],
            )
        )
        execution_node_context.sampling_size = execution_node_context.input_sizes[IMAGE_SOURCE_INPUT]
        if execution_node_context[REGIONS_SELECTION_PARAMETER] is not None:
            execution_node_context.region_report.extend(region_report_records)
        write_fits_pixels_callback(
            execution_node_context.output_path(RESULT_IMAGE_OUTPUT),
            frame_pixel_values,
        )

    shared_region_preview = Preview(IMAGE_SOURCE_INPUT, RESULT_IMAGE_OUTPUT)
    region_single_registration, region_batch_registration = register(
        SoftwareBundle(
            "region-test",
            NODE_IMAGE_LABEL,
            NODE_IMAGE_LABEL,
            (
                NodeDefinition(
                    "Regions",
                    NODE_IMAGE_LABEL,
                    (RESULT_IMAGE_OUTPUT,),
                    select_region_frame,
                    inputs=(IMAGE_SOURCE_INPUT,),
                    parameters=(
                        REGIONS_SELECTION_PARAMETER,
                        AUTOMATIC_FILTER_PARAMETER,
                    ),
                    execution=Batch(IMAGE_SOURCE_INPUT),
                    components=(
                        shared_region_preview,
                        Toggle(AUTOMATIC_FILTER_PARAMETER),
                        RegionsSelector(
                            shared_region_preview,
                            REGIONS_SELECTION_PARAMETER,
                            auto_filter=AUTOMATIC_FILTER_PARAMETER,
                        ),
                    ),
                ),
            ),
        )
    )
    for canvas_node_identifier, current_node_registration in (
        ("5", region_single_registration),
        ("6", region_batch_registration),
    ):
        node_cache_directory = tmp_path / canvas_node_identifier
        node_cache_directory.mkdir()
        node_result_store.attach_node_cache(
            1,
            canvas_node_identifier,
            node_cache_directory,
            current_node_registration.node.node_id,
        )

    region_payload_json = (
        '[{"x":2,"y":1,"width":3,"height":2,"override":{"sigma_high":1.8}},{"x":7,"y":6,"width":2,"height":1,"enabled":false}]'
    )
    supplied_parameter_values = {
        "image": generated_source_publication.execution_result_references[0],
        "regions": region_payload_json,
    }
    original_region_values = (
        Region(2, 1, 3, 2, override={"sigma_high": 1.8}),
        Region(7, 6, 2, 1, enabled=False),
    )
    expected_region_selection = (original_region_values, (9, 7))

    published_region_publication = run_node_operation(
        region_single_registration,
        node_result_store,
        1,
        "5",
        supplied_parameter_values,
        True,
    )
    assert observed_region_selections == [expected_region_selection]
    published_result_metadata = node_result_store.read_result_metadata(published_region_publication.execution_result_references[0])
    assert published_result_metadata.measured_region_reports == tuple(region_report_records)
    assert published_result_metadata.sampling_pixel_dimensions == (9, 7)
    published_receipt_payload = build_execution_receipt(
        region_single_registration,
        node_result_store,
        published_region_publication,
        supplied_parameter_values,
    )
    assert published_receipt_payload["region_report"] == region_report_records
    assert published_receipt_payload["sampling_size"] == (9, 7)

    cached_region_publication = run_node_operation(
        region_single_registration,
        node_result_store,
        1,
        "5",
        supplied_parameter_values,
        True,
    )
    assert cached_region_publication == published_region_publication
    cached_result_metadata = node_result_store.read_result_metadata(cached_region_publication.execution_result_references[0])
    assert cached_result_metadata.measured_region_reports == published_result_metadata.measured_region_reports
    assert cached_result_metadata.sampling_pixel_dimensions == published_result_metadata.sampling_pixel_dimensions
    cached_receipt_payload = build_execution_receipt(
        region_single_registration,
        node_result_store,
        cached_region_publication,
        supplied_parameter_values,
    )
    assert cached_receipt_payload["region_report"] == published_receipt_payload["region_report"]
    assert cached_receipt_payload["sampling_size"] == published_receipt_payload["sampling_size"]

    observed_region_selections.clear()
    batch_parameter_values = {
        "image": generated_source_publication.execution_result_references,
        "regions": region_payload_json,
    }
    all_frame_publication = run_node_operation(
        region_batch_registration,
        node_result_store,
        1,
        "6",
        batch_parameter_values,
        True,
    )
    assert len(all_frame_publication.execution_result_references) == 3
    assert observed_region_selections == [expected_region_selection] * 3
    for frame_result_reference in all_frame_publication.execution_result_references:
        frame_result_metadata = node_result_store.read_result_metadata(frame_result_reference)
        assert frame_result_metadata.measured_region_reports == ()
        assert frame_result_metadata.sampling_pixel_dimensions is None
    batch_receipt_payload = build_execution_receipt(
        region_batch_registration,
        node_result_store,
        all_frame_publication,
        batch_parameter_values,
    )
    assert "region_report" not in batch_receipt_payload
    assert "sampling_size" not in batch_receipt_payload

    formal_batch_publication = run_node_operation(
        region_batch_registration,
        node_result_store,
        1,
        "6",
        batch_parameter_values,
        False,
    )
    observed_region_selections.clear()
    trial_batch_publication = run_node_operation(
        region_batch_registration,
        node_result_store,
        1,
        "6",
        {**batch_parameter_values, "astrophoto_frame": 1},
        True,
    )
    assert trial_batch_publication.result_publication_kind == "preview" and trial_batch_publication != formal_batch_publication
    assert observed_region_selections == [expected_region_selection]
    assert node_result_store.read_result_metadata(trial_batch_publication.execution_result_references[0]).measured_region_reports == tuple(
        region_report_records
    )

    with pytest.raises(ValueError, match="Rectangle outside the original image"):
        run_node_operation(
            region_single_registration,
            node_result_store,
            1,
            "5",
            {
                **supplied_parameter_values,
                "regions": '[{"x":8,"y":0,"width":2,"height":1}]',
            },
            True,
        )
