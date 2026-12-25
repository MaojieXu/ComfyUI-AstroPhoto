"""Exercise optional image inputs across SDK registration, host schema, execution, and cache."""

import importlib
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace

import numpy
import pytest
from astropy.io import fits
from numpy.typing import NDArray

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.host.nodes.localization import build_node_locale_entry
from astrophoto.host.nodes.views import build_execution_receipt, build_view_schema
from astrophoto.nodes import (
    BatchExecutionPolicy,
    HostNodeDefinition,
    LocalizedTextValue,
    NodeExecutionContext,
    NodeInputPort,
    NodeOutputPort,
    NodePreviewComponent,
    NodeRegistrationRecord,
    SoftwareBundleDefinition,
    register_software_bundles,
)
from astrophoto.services.nodes.execution import PublishedNodeExecutionResult, run_node_operation
from astrophoto.services.nodes.results import NodeResultStore, PublishedNodeReference

IMAGE_DISPLAY_LABEL = LocalizedTextValue("Image", "图像")
REFERENCE_DISPLAY_LABEL = LocalizedTextValue("Reference", "参考图")
GAIN_DISPLAY_LABEL = LocalizedTextValue("Gain", "增益")

IMAGE_INPUT_PORT = NodeInputPort.create_image_input(
    "image", port_display_label=IMAGE_DISPLAY_LABEL
)
REFERENCE_INPUT_PORT = NodeInputPort.create_optional_image_input(
    "reference",
    port_display_label=REFERENCE_DISPLAY_LABEL,
)
GAIN_INPUT_PORT = NodeInputPort.create_optional_image_input(
    "gain", port_display_label=GAIN_DISPLAY_LABEL
)

SOURCE_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "image", port_display_label=IMAGE_DISPLAY_LABEL
)
SOURCE_REFERENCE_OUTPUT = NodeOutputPort.create_image_output(
    "reference", port_display_label=REFERENCE_DISPLAY_LABEL
)
SOURCE_FRAMES_OUTPUT = NodeOutputPort.create_sequence_output(
    "frames", port_display_label=IMAGE_DISPLAY_LABEL, sequence_member_count=2
)
RESULT_IMAGE_OUTPUT = NodeOutputPort.create_image_output(
    "result", port_display_label=IMAGE_DISPLAY_LABEL
)
OPTIONAL_CONTRACT_DEFINITION = HostNodeDefinition(
    "AstroPhotoSdkOptionalContract",
    IMAGE_DISPLAY_LABEL,
    (RESULT_IMAGE_OUTPUT,),
    lambda node_execution_context: None,
    declared_input_ports=(IMAGE_INPUT_PORT, REFERENCE_INPUT_PORT),
    batch_execution_policy=BatchExecutionPolicy(IMAGE_INPUT_PORT),
)


type FloatPixelArray = NDArray[numpy.float32]


def _write_fits_pixels(
    output_filesystem_path: Path,
    output_pixel_values: FloatPixelArray,
    fits_header_record: fits.Header,
) -> None:
    """Write one FITS pixel array to an explicit output path.

    Args:
        output_filesystem_path: Destination path for the synthetic FITS output.
        output_pixel_values: Float32 pixels to persist.
        fits_header_record: Header values attached to the FITS output.
    """
    fits.writeto(
        output_filesystem_path,
        output_pixel_values,
        header=fits_header_record,
        overwrite=True,
    )


def _read_fits_pixels(
    input_filesystem_path: Path,
) -> tuple[FloatPixelArray, fits.Header]:
    """Read one FITS pixel array as float32 together with its header.

    Args:
        input_filesystem_path: FITS path to decode.

    Returns:
        Float32 pixel values and the decoded FITS header.
    """
    decoded_pixel_values, decoded_header_record = fits.getdata(
        input_filesystem_path,
        header=True,
        memmap=False,
    )
    return numpy.asarray(decoded_pixel_values, dtype=numpy.float32), decoded_header_record


@dataclass(frozen=True)
class OptionalImageFixtureRecord:
    """Registered optional-image node fixtures and their shared result store."""

    source_node_registration: NodeRegistrationRecord
    single_node_registration: NodeRegistrationRecord
    batch_node_registration: NodeRegistrationRecord
    result_node_store: NodeResultStore
    seen_execution_records: list[dict[str, object]]


def _build_optional_fixture(
    temporary_data_root: Path,
) -> OptionalImageFixtureRecord:
    """Build isolated optional-image node fixtures and cache states.

    Args:
        temporary_data_root: Temporary data root for node cache directories.

    Returns:
        Fixture record containing registrations, result store, and observations.
    """
    seen_execution_records: list[dict[str, object]] = []

    def write_synthetic_sources(node_execution_context: NodeExecutionContext) -> None:
        """Write synthetic single images and a two-frame sequence.

        Args:
            node_execution_context: Node context supplying staged output paths.
        """
        fits_header_record = fits.Header({"ROWORDER": "TOP-DOWN"})
        _write_fits_pixels(
            node_execution_context.get_output_path(SOURCE_IMAGE_OUTPUT),
            numpy.full((6, 8), 2.0, dtype=numpy.float32),
            fits_header_record.copy(),
        )
        _write_fits_pixels(
            node_execution_context.get_output_path(SOURCE_REFERENCE_OUTPUT),
            numpy.full((6, 8), 5.0, dtype=numpy.float32),
            fits_header_record.copy(),
        )
        for frame_ordinal_index, frame_fill_value in enumerate((1.0, 10.0)):
            _write_fits_pixels(
                node_execution_context.get_output_path(
                    SOURCE_FRAMES_OUTPUT,
                    frame_ordinal_index,
                ),
                numpy.full((6, 8), frame_fill_value, dtype=numpy.float32),
                fits_header_record.copy(),
            )

    def apply_optional_inputs(node_execution_context: NodeExecutionContext) -> None:
        """Apply connected optional reference and gain images to the input.

        Args:
            node_execution_context: Node context supplying inputs and output paths.
        """
        input_pixel_values, fits_header_record = _read_fits_pixels(node_execution_context[IMAGE_INPUT_PORT])
        reference_image_path = node_execution_context[REFERENCE_INPUT_PORT]
        gain_image_path = node_execution_context[GAIN_INPUT_PORT]
        seen_execution_records.append(
            {
                "image": node_execution_context[IMAGE_INPUT_PORT],
                "reference": reference_image_path,
                "gain": gain_image_path,
                "reference_size": node_execution_context.input_sizes_by_port.get(REFERENCE_INPUT_PORT),
                "gain_size": node_execution_context.input_sizes_by_port.get(GAIN_INPUT_PORT),
            }
        )
        if reference_image_path is not None:
            input_pixel_values = input_pixel_values + _read_fits_pixels(reference_image_path)[0]
        if gain_image_path is not None:
            input_pixel_values = input_pixel_values * _read_fits_pixels(gain_image_path)[0]
        _write_fits_pixels(
            node_execution_context.get_output_path(RESULT_IMAGE_OUTPUT),
            input_pixel_values,
            fits_header_record,
        )

    registered_entries_by_node_identifier = {
        registered_node_entry.declared_node_definition.node_type_identifier: registered_node_entry
        for registered_node_entry in register_software_bundles(
            SoftwareBundleDefinition(
                "sdk-optional",
                IMAGE_DISPLAY_LABEL,
                IMAGE_DISPLAY_LABEL,
                (
                    HostNodeDefinition(
                        "AstroPhotoSdkOptionalSource",
                        IMAGE_DISPLAY_LABEL,
                        (
                            SOURCE_IMAGE_OUTPUT,
                            SOURCE_REFERENCE_OUTPUT,
                            SOURCE_FRAMES_OUTPUT,
                        ),
                        write_synthetic_sources,
                    ),
                    HostNodeDefinition(
                        "AstroPhotoSdkOptionalInput",
                        IMAGE_DISPLAY_LABEL,
                        (RESULT_IMAGE_OUTPUT,),
                        apply_optional_inputs,
                        declared_input_ports=(
                            IMAGE_INPUT_PORT,
                            REFERENCE_INPUT_PORT,
                            GAIN_INPUT_PORT,
                        ),
                        declared_component_descriptors=(
                            NodePreviewComponent(
                                IMAGE_INPUT_PORT,
                                REFERENCE_INPUT_PORT,
                                GAIN_INPUT_PORT,
                                RESULT_IMAGE_OUTPUT,
                                default_preview_port=RESULT_IMAGE_OUTPUT,
                            ),
                        ),
                        batch_execution_policy=BatchExecutionPolicy(IMAGE_INPUT_PORT),
                    ),
                ),
            )
        )
    }
    source_node_entry = registered_entries_by_node_identifier["AstroPhotoSdkOptionalSource"]
    single_node_entry = registered_entries_by_node_identifier["AstroPhotoSdkOptionalInput"]
    batch_node_entry = registered_entries_by_node_identifier["AstroPhotoSdkOptionalInputBatch"]
    result_node_store = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    for cache_node_identifier, registered_node_entry in (
        ("1", source_node_entry),
        ("2", single_node_entry),
        ("3", batch_node_entry),
    ):
        node_cache_directory = temporary_data_root / cache_node_identifier
        node_cache_directory.mkdir()
        result_node_store.attach_node_cache(
            1,
            cache_node_identifier,
            node_cache_directory,
            registered_node_entry.declared_node_definition.node_type_identifier,
        )
    return OptionalImageFixtureRecord(
        source_node_entry,
        single_node_entry,
        batch_node_entry,
        result_node_store,
        seen_execution_records,
    )


def _resolve_single_reference(
    published_execution_result: PublishedNodeExecutionResult,
) -> PublishedNodeReference:
    """Resolve the single result port reference from one publication.

    Args:
        published_execution_result: Publication returned by the node operation.

    Returns:
        Published reference for the result image port.
    """
    resolved_node_reference = published_execution_result.resolve_output_port(RESULT_IMAGE_OUTPUT)
    assert isinstance(resolved_node_reference, PublishedNodeReference)
    return resolved_node_reference


def _read_published_output(
    result_node_store: NodeResultStore,
    published_node_reference: PublishedNodeReference,
    *,
    is_formal_lease: bool,
) -> tuple[FloatPixelArray, fits.Header]:
    """Lease and decode one published image output.

    Args:
        result_node_store: Store owning the published result.
        published_node_reference: Published reference to lease.
        is_formal_lease: Whether only a formal output lease is allowed.

    Returns:
        Float32 pixel values and the decoded FITS header.
    """
    with result_node_store.acquire_result_path(
        published_node_reference,
        is_formal_lease=is_formal_lease,
    ) as leased_output_path:
        return _read_fits_pixels(leased_output_path)


def test_optional_image_declaration_batch_and_view_projection() -> None:
    assert (
        IMAGE_INPUT_PORT.port_media_kind,
        IMAGE_INPUT_PORT.is_port_optional,
    ) == ("image", False)
    assert (
        REFERENCE_INPUT_PORT.port_media_kind,
        REFERENCE_INPUT_PORT.is_port_optional,
    ) == ("image", True)
    single_node_registration, batch_node_registration = register_software_bundles(
        SoftwareBundleDefinition(
            "optional-contract",
            IMAGE_DISPLAY_LABEL,
            IMAGE_DISPLAY_LABEL,
            (OPTIONAL_CONTRACT_DEFINITION,),
        )
    )

    assert (
        single_node_registration.registered_input_ports[0] is IMAGE_INPUT_PORT
        and single_node_registration.registered_input_ports[1] is REFERENCE_INPUT_PORT
    )
    assert (
        batch_node_registration.registered_input_ports[0].port_media_kind == "sequence"
        and not batch_node_registration.registered_input_ports[0].is_port_optional
    )
    assert (
        batch_node_registration.registered_input_ports[1].port_media_kind == "image"
        and batch_node_registration.registered_input_ports[1].is_port_optional
    )
    assert build_view_schema(single_node_registration)["inputs"] == [
        "image",
        "reference",
    ]
    assert build_view_schema(batch_node_registration)["inputs"] == [
        "image",
        "reference",
    ]
    assert build_view_schema(batch_node_registration)["batch"] == "image"
    assert set(build_node_locale_entry(single_node_registration)["inputs"]) == {"image", "reference"}

    with pytest.raises(ValueError, match="Invalid batch source"):
        replace(
            OPTIONAL_CONTRACT_DEFINITION,
            batch_execution_policy=BatchExecutionPolicy(REFERENCE_INPUT_PORT),
        )


def test_host_schema_marks_optional_image_port(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeCustomInputType:
        """Represent one custom ComfyUI input type used by the fake io module."""

        def __init__(self, input_type_name: str) -> None:
            """Store the fake custom input type name.

            Args:
                input_type_name: Custom ComfyUI type identifier string.
            """
            self.input_type_name = input_type_name

    class FakeMultiTypeInput:
        """Represent one multi-type ComfyUI input descriptor for fake io."""

        def __init__(
            self,
            input_identifier_text: str,
            accepted_input_types: list[FakeCustomInputType],
            **input_construction_options,
        ) -> None:
            """Store fake input identity, accepted types, and optional options.

            Args:
                input_identifier_text: Host input identifier.
                accepted_input_types: Custom input types accepted by the port.
                input_construction_options: Optional display and optionality options.
            """
            self.input_identifier_text = input_identifier_text
            self.accepted_input_types = accepted_input_types
            self.display_name_text = input_construction_options.get("display_name")
            self.is_optional_input = bool(input_construction_options.get("optional", False))

    fake_comfy_io = SimpleNamespace(
        Custom=FakeCustomInputType,
        MultiType=SimpleNamespace(Input=FakeMultiTypeInput),
    )
    factory_module_name = "astrophoto.host.nodes.factory"
    node_package_module = sys.modules.get("astrophoto.host.nodes")
    previous_factory_attribute = vars(node_package_module).get("factory") if node_package_module is not None else None
    previous_factory_module = sys.modules.pop(factory_module_name, None)
    monkeypatch.setitem(
        sys.modules,
        "comfy_api.latest",
        SimpleNamespace(io=fake_comfy_io),
    )
    try:
        loaded_factory_module = importlib.import_module(factory_module_name)
        required_input_widget = loaded_factory_module._build_input_port(
            IMAGE_INPUT_PORT,
            False,
        )
        optional_input_widget = loaded_factory_module._build_input_port(
            REFERENCE_INPUT_PORT,
            False,
        )
    finally:
        sys.modules.pop(factory_module_name, None)
        if previous_factory_module is not None:
            sys.modules[factory_module_name] = previous_factory_module
        if node_package_module is not None:
            if previous_factory_attribute is None:
                vars(node_package_module).pop("factory", None)
            else:
                node_package_module.factory = previous_factory_attribute

    assert required_input_widget.input_identifier_text == "image" and required_input_widget.is_optional_input is False
    assert optional_input_widget.input_identifier_text == "reference" and optional_input_widget.is_optional_input is True
    assert optional_input_widget.display_name_text == "Reference"
    assert [custom_input_type.input_type_name for custom_input_type in optional_input_widget.accepted_input_types] == [
        "ASTROPHOTO_IMAGE",
        "IMAGE_PATH",
    ]


def test_optional_image_defaults_to_none_and_disconnect_invalidates_cache(tmp_path: Path) -> None:
    optional_image_fixture = _build_optional_fixture(tmp_path)
    generated_source_result = run_node_operation(
        optional_image_fixture.source_node_registration,
        optional_image_fixture.result_node_store,
        1,
        "1",
        {},
        False,
    )
    base_image_reference = generated_source_result.resolve_output_port(SOURCE_IMAGE_OUTPUT)
    reference_image_reference = generated_source_result.resolve_output_port(SOURCE_REFERENCE_OUTPUT)
    assert isinstance(base_image_reference, PublishedNodeReference) and isinstance(
        reference_image_reference,
        PublishedNodeReference,
    )

    absent_reference_result = run_node_operation(
        optional_image_fixture.single_node_registration,
        optional_image_fixture.result_node_store,
        1,
        "2",
        {"image": base_image_reference},
        False,
    )
    assert optional_image_fixture.seen_execution_records[-1]["reference"] is None
    assert optional_image_fixture.seen_execution_records[-1]["gain"] is None
    assert optional_image_fixture.seen_execution_records[-1]["reference_size"] is None
    assert optional_image_fixture.seen_execution_records[-1]["gain_size"] is None
    numpy.testing.assert_array_equal(
        _read_published_output(
            optional_image_fixture.result_node_store,
            _resolve_single_reference(absent_reference_result),
            is_formal_lease=True,
        )[0],
        numpy.full((6, 8), 2.0, dtype=numpy.float32),
    )
    cached_absent_result = run_node_operation(
        optional_image_fixture.single_node_registration,
        optional_image_fixture.result_node_store,
        1,
        "2",
        {"image": base_image_reference, "reference": None, "gain": None},
        False,
    )
    assert cached_absent_result == absent_reference_result

    connected_reference_result = run_node_operation(
        optional_image_fixture.single_node_registration,
        optional_image_fixture.result_node_store,
        1,
        "2",
        {
            "image": base_image_reference,
            "reference": reference_image_reference,
        },
        False,
    )
    assert connected_reference_result != absent_reference_result
    assert optional_image_fixture.seen_execution_records[-1]["reference"] is not None
    assert optional_image_fixture.seen_execution_records[-1]["gain"] is None
    assert optional_image_fixture.seen_execution_records[-1]["reference_size"] == (8, 6)
    assert (
        "reference"
        in build_execution_receipt(
            optional_image_fixture.single_node_registration,
            optional_image_fixture.result_node_store,
            connected_reference_result,
            {
                "image": base_image_reference,
                "reference": reference_image_reference,
            },
        )["parents"]
    )
    numpy.testing.assert_array_equal(
        _read_published_output(
            optional_image_fixture.result_node_store,
            _resolve_single_reference(connected_reference_result),
            is_formal_lease=True,
        )[0],
        numpy.full((6, 8), 7.0, dtype=numpy.float32),
    )
    assert (
        run_node_operation(
            optional_image_fixture.single_node_registration,
            optional_image_fixture.result_node_store,
            1,
            "2",
            {
                "image": base_image_reference,
                "reference": reference_image_reference,
            },
            False,
        )
        == connected_reference_result
    )

    gain_only_result = run_node_operation(
        optional_image_fixture.single_node_registration,
        optional_image_fixture.result_node_store,
        1,
        "2",
        {"image": base_image_reference, "gain": reference_image_reference},
        False,
    )
    assert gain_only_result != connected_reference_result
    assert optional_image_fixture.seen_execution_records[-1]["reference"] is None
    assert optional_image_fixture.seen_execution_records[-1]["gain"] is not None
    assert optional_image_fixture.seen_execution_records[-1]["gain_size"] == (8, 6)
    numpy.testing.assert_array_equal(
        _read_published_output(
            optional_image_fixture.result_node_store,
            _resolve_single_reference(gain_only_result),
            is_formal_lease=True,
        )[0],
        numpy.full((6, 8), 10.0, dtype=numpy.float32),
    )

    disconnected_reference_result = run_node_operation(
        optional_image_fixture.single_node_registration,
        optional_image_fixture.result_node_store,
        1,
        "2",
        {"image": base_image_reference},
        False,
    )
    assert disconnected_reference_result != connected_reference_result and disconnected_reference_result != gain_only_result
    assert optional_image_fixture.seen_execution_records[-1]["reference"] is None
    assert optional_image_fixture.seen_execution_records[-1]["gain"] is None
    assert (
        "reference"
        not in build_execution_receipt(
            optional_image_fixture.single_node_registration,
            optional_image_fixture.result_node_store,
            disconnected_reference_result,
            {"image": base_image_reference},
        )["parents"]
    )
    numpy.testing.assert_array_equal(
        _read_published_output(
            optional_image_fixture.result_node_store,
            _resolve_single_reference(disconnected_reference_result),
            is_formal_lease=True,
        )[0],
        numpy.full((6, 8), 2.0, dtype=numpy.float32),
    )


def test_optional_image_is_fixed_for_batch_preview_and_formal(tmp_path: Path) -> None:
    optional_image_fixture = _build_optional_fixture(tmp_path)
    generated_source_result = run_node_operation(
        optional_image_fixture.source_node_registration,
        optional_image_fixture.result_node_store,
        1,
        "1",
        {},
        False,
    )
    source_frame_references = generated_source_result.resolve_output_port(SOURCE_FRAMES_OUTPUT)
    reference_image_reference = generated_source_result.resolve_output_port(SOURCE_REFERENCE_OUTPUT)
    assert isinstance(source_frame_references, tuple) and len(source_frame_references) == 2
    assert isinstance(reference_image_reference, PublishedNodeReference)

    optional_image_fixture.seen_execution_records.clear()
    absent_trial_result = run_node_operation(
        optional_image_fixture.batch_node_registration,
        optional_image_fixture.result_node_store,
        1,
        "3",
        {"image": source_frame_references, "astrophoto_frame": 1},
        True,
    )
    assert absent_trial_result.result_publication_kind == "preview"
    assert tuple(
        published_result_reference.output_port_identifier for published_result_reference in absent_trial_result.execution_result_references
    ) == ("result.1",)
    assert optional_image_fixture.seen_execution_records[-1]["reference"] is None
    output_pixel_values, _ = _read_published_output(
        optional_image_fixture.result_node_store,
        absent_trial_result.execution_result_references[0],
        is_formal_lease=False,
    )
    assert output_pixel_values.shape == (6, 8)
    numpy.testing.assert_array_equal(
        output_pixel_values,
        numpy.full((6, 8), 10.0, dtype=numpy.float32),
    )
    assert (
        optional_image_fixture.result_node_store.read_result_metadata(absent_trial_result.execution_result_references[0]).member_frame_count
        == 2
    )

    optional_image_fixture.seen_execution_records.clear()
    connected_trial_result = run_node_operation(
        optional_image_fixture.batch_node_registration,
        optional_image_fixture.result_node_store,
        1,
        "3",
        {
            "image": source_frame_references,
            "reference": reference_image_reference,
            "astrophoto_frame": 1,
        },
        True,
    )
    assert connected_trial_result != absent_trial_result
    assert optional_image_fixture.seen_execution_records[-1]["reference"] is not None
    assert optional_image_fixture.seen_execution_records[-1]["reference_size"] == (8, 6)
    output_pixel_values, _ = _read_published_output(
        optional_image_fixture.result_node_store,
        connected_trial_result.execution_result_references[0],
        is_formal_lease=False,
    )
    assert output_pixel_values.shape == (6, 8)
    numpy.testing.assert_array_equal(
        output_pixel_values,
        numpy.full((6, 8), 15.0, dtype=numpy.float32),
    )

    optional_image_fixture.seen_execution_records.clear()
    trial_all_frames_result = run_node_operation(
        optional_image_fixture.batch_node_registration,
        optional_image_fixture.result_node_store,
        1,
        "3",
        {
            "image": source_frame_references,
            "reference": reference_image_reference,
        },
        True,
    )
    assert tuple(
        published_result_reference.output_port_identifier
        for published_result_reference in trial_all_frames_result.execution_result_references
    ) == ("result.0", "result.1")
    assert len(optional_image_fixture.seen_execution_records) == 2
    assert optional_image_fixture.seen_execution_records[0]["reference"] is not None
    assert optional_image_fixture.seen_execution_records[0]["reference"] == optional_image_fixture.seen_execution_records[1]["reference"]
    assert optional_image_fixture.seen_execution_records[0]["image"] != optional_image_fixture.seen_execution_records[1]["image"]
    for published_result_reference, expected_pixel_value in zip(
        trial_all_frames_result.execution_result_references,
        (6.0, 15.0),
        strict=True,
    ):
        output_pixel_values, _ = _read_published_output(
            optional_image_fixture.result_node_store,
            published_result_reference,
            is_formal_lease=False,
        )
        assert output_pixel_values.shape == (6, 8)
        numpy.testing.assert_array_equal(
            output_pixel_values,
            numpy.full((6, 8), expected_pixel_value, dtype=numpy.float32),
        )

    optional_image_fixture.seen_execution_records.clear()
    formal_batch_result = run_node_operation(
        optional_image_fixture.batch_node_registration,
        optional_image_fixture.result_node_store,
        1,
        "3",
        {
            "image": source_frame_references,
            "reference": reference_image_reference,
        },
        False,
    )
    assert tuple(
        published_result_reference.output_port_identifier for published_result_reference in formal_batch_result.execution_result_references
    ) == ("result.0", "result.1")
    assert len(optional_image_fixture.seen_execution_records) == 2
    assert optional_image_fixture.seen_execution_records[0]["reference"] == optional_image_fixture.seen_execution_records[1]["reference"]
    assert optional_image_fixture.seen_execution_records[0]["reference_size"] == (8, 6)
    for published_result_reference, expected_pixel_value in zip(
        formal_batch_result.execution_result_references,
        (6.0, 15.0),
        strict=True,
    ):
        output_pixel_values, _ = _read_published_output(
            optional_image_fixture.result_node_store,
            published_result_reference,
            is_formal_lease=True,
        )
        assert output_pixel_values.shape == (6, 8)
        numpy.testing.assert_array_equal(
            output_pixel_values,
            numpy.full((6, 8), expected_pixel_value, dtype=numpy.float32),
        )
    assert (
        run_node_operation(
            optional_image_fixture.batch_node_registration,
            optional_image_fixture.result_node_store,
            1,
            "3",
            {
                "image": source_frame_references,
                "reference": reference_image_reference,
            },
            False,
        )
        == formal_batch_result
    )

    optional_image_fixture.seen_execution_records.clear()
    disconnected_batch_result = run_node_operation(
        optional_image_fixture.batch_node_registration,
        optional_image_fixture.result_node_store,
        1,
        "3",
        {"image": source_frame_references},
        False,
    )
    assert disconnected_batch_result != formal_batch_result
    assert len(optional_image_fixture.seen_execution_records) == 2
    assert (
        optional_image_fixture.seen_execution_records[0]["reference"] is None
        and optional_image_fixture.seen_execution_records[1]["reference"] is None
    )
    for published_result_reference, expected_pixel_value in zip(
        disconnected_batch_result.execution_result_references,
        (1.0, 10.0),
        strict=True,
    ):
        output_pixel_values, _ = _read_published_output(
            optional_image_fixture.result_node_store,
            published_result_reference,
            is_formal_lease=True,
        )
        numpy.testing.assert_array_equal(
            output_pixel_values,
            numpy.full((6, 8), expected_pixel_value, dtype=numpy.float32),
        )
