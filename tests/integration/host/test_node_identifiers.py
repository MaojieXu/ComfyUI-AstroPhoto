"""Exercise execution and cache node identifier boundaries across host adapters."""

import sys
from contextlib import nullcontext
from contextvars import ContextVar
from dataclasses import replace
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

import numpy
import pytest
from pydantic import ValidationError
from tests.support.nodes.canvas import publish_fixture_frames
from tests.support.nodes.examples import SDK_EXAMPLE_BUNDLE, SDK_FRAMES_OUTPUT, SDK_IMAGE_OUTPUT

from astrophoto.core.config.system import RuntimeCacheSettings, RuntimeSystemSettings
from astrophoto.host.nodes.identifiers import (
    convert_cache_to_execution_node_identifier,
    convert_execution_to_cache_node_identifier,
)
from astrophoto.host.nodes.views import build_execution_receipt
from astrophoto.nodes import (
    HostNodeDefinition,
    LocalizedTextValue,
    NodeInputPort,
    NodeOutputPort,
    NodePreviewComponent,
    SoftwareBundleDefinition,
    register_software_bundles,
)
from astrophoto.schemas.node_preview import PublishedResultReference
from astrophoto.services.nodes.execution import run_node_operation
from astrophoto.services.nodes.results import AuthorizedSourceFile, NodeResultStore, PublishedResultMetadata
from astrophoto.storage.matrices import read_image_array
from astrophoto.storage.media.staging import write_image_directory

IMPORT_TEST_OUTPUT = NodeOutputPort.create_image_output("file_path", port_display_label=LocalizedTextValue("File", "文件"))
IMPORT_TEST_DEFINITION = HostNodeDefinition(
    "AstroPhotoSdkImportFixture",
    LocalizedTextValue("Import", "导入"),
    (IMPORT_TEST_OUTPUT,),
    None,
    declared_component_descriptors=(NodePreviewComponent(IMPORT_TEST_OUTPUT),),
    resource_action_kind="collect",
    resource_execution_callback=lambda resource_node_context, supplied_parameter_values: 77,
)


MATRIX_SOURCE_DEFINITION = replace(
    IMPORT_TEST_DEFINITION,
    node_type_identifier="AstroPhotoSdkMatrixSource",
    resource_action_kind="matrix",
    resource_execution_callback=None,
    declared_output_ports=(SDK_IMAGE_OUTPUT,),
    declared_component_descriptors=(NodePreviewComponent(SDK_IMAGE_OUTPUT),),
)


def build_fake_native_tensor(pixel_array_values):
    """Wrap a NumPy pixel array in the minimal torch.Tensor protocol.

    Args:
        pixel_array_values: NumPy array standing in for native pixel storage.

    Returns:
        Proxy exposing detach, to, numpy, shape, and ndim.
    """
    tensor_proxy_value = SimpleNamespace(
        shape=pixel_array_values.shape,
        ndim=pixel_array_values.ndim,
    )
    tensor_proxy_value.detach = lambda: tensor_proxy_value
    tensor_proxy_value.to = lambda **conversion_keyword_options: tensor_proxy_value
    tensor_proxy_value.numpy = lambda: pixel_array_values
    return tensor_proxy_value


def build_fake_node_output(*output_port_values, **node_output_keyword_options):
    """Build a minimal NodeOutput record for host adapter tests.

    Args:
        output_port_values: Native output values returned by the node.
        node_output_keyword_options: Additional keyword options including UI metadata.

    Returns:
        Simplified node output record exposing values and UI metadata.
    """
    return SimpleNamespace(values=output_port_values, ui=node_output_keyword_options.get("ui"))


@pytest.fixture
def provide_fake_comfy_modules(monkeypatch):
    """Install a minimal comfy_api module for host node adapter tests.

    Args:
        monkeypatch: Pytest fixture managing temporary module replacements.
    """
    fake_comfy_io = SimpleNamespace(ComfyNode=object, NodeOutput=build_fake_node_output)
    fake_comfy_module = ModuleType("comfy_api.latest")
    fake_comfy_module.io = fake_comfy_io
    fake_prompt_identifier_module = ModuleType("comfy_execution.utils")
    fake_prompt_identifier_module.current_prompt_id = ContextVar(
        "current_prompt_id",
        default="host-test-prompt",
    )
    fake_comfy_model_management = ModuleType("comfy.model_management")
    fake_comfy_model_management.throw_exception_if_processing_interrupted = lambda: None
    fake_torch_module = ModuleType("torch")
    fake_torch_module.Tensor = SimpleNamespace
    fake_torch_module.float32 = numpy.float32
    fake_torch_module.from_numpy = build_fake_native_tensor
    host_node_module_names = (
        "astrophoto.host.nodes.image",
        "astrophoto.host.nodes.preview",
        "astrophoto.host.nodes.factory",
    )
    saved_host_modules_by_name = {
        host_node_module_name: sys.modules.get(host_node_module_name) for host_node_module_name in host_node_module_names
    }
    for host_node_module_name in host_node_module_names:
        sys.modules.pop(host_node_module_name, None)
    monkeypatch.setitem(sys.modules, "comfy_api.latest", fake_comfy_module)
    monkeypatch.setitem(
        sys.modules,
        "comfy_execution.utils",
        fake_prompt_identifier_module,
    )
    monkeypatch.setitem(
        sys.modules,
        "comfy.model_management",
        fake_comfy_model_management,
    )
    monkeypatch.setitem(sys.modules, "torch", fake_torch_module)
    try:
        yield
    finally:
        for host_node_module_name, saved_host_module in saved_host_modules_by_name.items():
            if saved_host_module is None:
                sys.modules.pop(host_node_module_name, None)
            else:
                sys.modules[host_node_module_name] = saved_host_module


def attach_test_node_cache(
    node_result_store,
    target_canvas_identifier,
    cache_node_identifier,
    node_cache_root,
    registered_node_type,
):
    """Attach one temporary node cache state to the result store.

    Args:
        node_result_store: Store receiving the attached cache state.
        target_canvas_identifier: Canvas identifier owning the node.
        cache_node_identifier: Dot-separated cache node identifier.
        node_cache_root: Root directory for temporary node cache folders.
        registered_node_type: Registered node type expected at the identifier.
    """
    node_cache_directory = node_cache_root / cache_node_identifier.replace(".", "_")
    node_cache_directory.mkdir(parents=True, exist_ok=True)
    node_result_store.attach_node_cache(
        target_canvas_identifier,
        cache_node_identifier,
        node_cache_directory,
        registered_node_type,
    )


def build_native_test_registration(node_type_identifier, display_title_text):
    """Build a registered native IMAGE node fixture.

    Args:
        node_type_identifier: Registered type of the native IMAGE node.
        display_title_text: Bilingual display title text.

    Returns:
        Registered native IMAGE node entry.
    """

    def return_input_pixels(executable_file_path, input_pixel_values, **backend_keyword_options):
        """Return input pixels unchanged for native host adapter tests.

        Args:
            executable_file_path: External program executable path supplied by the host.
            input_pixel_values: Float32 native IMAGE pixels to return unchanged.
            backend_keyword_options: Source reference, cancellation, and parameter options.
        """
        return numpy.asarray(input_pixel_values, dtype=numpy.float32)

    return register_software_bundles(
        SoftwareBundleDefinition(
            f"bundle-{node_type_identifier}",
            LocalizedTextValue(display_title_text, display_title_text),
            LocalizedTextValue(display_title_text, display_title_text),
            (
                HostNodeDefinition(
                    node_type_identifier,
                    LocalizedTextValue(display_title_text, display_title_text),
                    (
                        NodeOutputPort.create_image_output(
                            "image",
                            port_display_label=LocalizedTextValue("Image", "图像"),
                        ),
                    ),
                    None,
                    declared_input_ports=(
                        NodeInputPort.create_image_input(
                            "image",
                            port_display_label=LocalizedTextValue("Image", "图像"),
                        ),
                    ),
                    image_backend_callback=return_input_pixels,
                ),
            ),
        )
    )[0]


def publish_native_tensor(
    node_result_store,
    target_canvas_identifier,
    cache_node_identifier,
    registered_node_type,
    native_pixel_tensor,
):
    """Publish one native tensor directly into the node result store.

    Args:
        node_result_store: Store receiving the native publication.
        target_canvas_identifier: Canvas identifier owning the node.
        cache_node_identifier: Dot-separated cache node identifier.
        registered_node_type: Registered node type expected at the identifier.
        native_pixel_tensor: Native tensor object stored by identity.

    Returns:
        Published node reference for the native tensor port.
    """
    with node_result_store.open_native_image_writer(
        target_canvas_identifier,
        cache_node_identifier,
        "output",
        registered_node_type,
    ) as (writer_cancel_event, publish_native_image):
        return publish_native_image(
            "image",
            native_pixel_tensor,
            PublishedResultMetadata(),
            None,
        )


@pytest.mark.parametrize(
    ("execution_node_identifier", "cache_node_identifier"),
    [("1", "1"), ("12:34", "12.34"), ("12:34:56", "12.34.56")],
)
def test_node_identifiers_round_trip_root_and_subgraph(execution_node_identifier, cache_node_identifier):
    assert convert_execution_to_cache_node_identifier(execution_node_identifier) == cache_node_identifier
    assert convert_cache_to_execution_node_identifier(cache_node_identifier) == execution_node_identifier


@pytest.mark.parametrize(
    ("execution_node_identifier", "cache_node_identifier"),
    [("1", "1"), ("12:34", "12.34")],
)
def test_node_fingerprint_stores_cache_identity_for_subgraph(
    tmp_path,
    provide_fake_comfy_modules,
    execution_node_identifier,
    cache_node_identifier,
):
    from astrophoto.host.nodes.factory import build_host_node_adapter

    source_node_registration = register_software_bundles(SDK_EXAMPLE_BUNDLE)[0]
    node_result_store = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    attach_test_node_cache(
        node_result_store,
        1,
        cache_node_identifier,
        tmp_path,
        source_node_registration.declared_node_definition.node_type_identifier,
    )
    host_node_adapter = build_host_node_adapter(
        SimpleNamespace(
            canvas_result_cache=SimpleNamespace(node_result_store=node_result_store),
        ),
        source_node_registration,
    )
    host_node_adapter.hidden = SimpleNamespace(unique_id=execution_node_identifier)

    original_input_fingerprint = host_node_adapter.fingerprint_inputs(
        astrophoto_canvas_id=1,
        level=3,
    )
    repeated_input_fingerprint = host_node_adapter.fingerprint_inputs(
        astrophoto_canvas_id=1,
        level=3,
    )
    changed_input_fingerprint = host_node_adapter.fingerprint_inputs(
        astrophoto_canvas_id=1,
        level=4,
    )

    assert original_input_fingerprint == repeated_input_fingerprint
    assert changed_input_fingerprint != original_input_fingerprint
    assert (1, cache_node_identifier) in node_result_store.node_states_by_identifier
    if cache_node_identifier != execution_node_identifier:
        assert (1, execution_node_identifier) not in node_result_store.node_states_by_identifier


@pytest.mark.parametrize(
    ("execution_node_identifier", "cache_node_identifier"),
    [("1", "1"), ("12:34", "12.34")],
)
def test_non_native_host_execution_separates_prompt_and_cache_identifiers(
    tmp_path,
    provide_fake_comfy_modules,
    execution_node_identifier,
    cache_node_identifier,
):
    from astrophoto.host.nodes.factory import build_host_node_adapter

    source_node_registration = register_software_bundles(SDK_EXAMPLE_BUNDLE)[0]
    node_result_store = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    attach_test_node_cache(
        node_result_store,
        1,
        cache_node_identifier,
        tmp_path,
        source_node_registration.declared_node_definition.node_type_identifier,
    )
    library_service_binding = SimpleNamespace(
        active_library_services=SimpleNamespace(
            canvas_result_cache=SimpleNamespace(node_result_store=node_result_store),
            library_media_runtime=None,
        )
    )
    bound_application_instance = SimpleNamespace(
        software_registry_service=SimpleNamespace(is_software_enabled=lambda node_software_bundle: True),
        application_runtime_context=SimpleNamespace(is_trusted_local_host=True),
        library_storage_manager=SimpleNamespace(
            acquire_library_service_binding=lambda: nullcontext(library_service_binding),
        ),
    )
    host_node_adapter = build_host_node_adapter(
        bound_application_instance,
        source_node_registration,
    )
    host_node_adapter.hidden = SimpleNamespace(
        unique_id=execution_node_identifier,
        prompt={},
    )

    executed_node_output = host_node_adapter.execute(
        astrophoto_canvas_id=1,
        astrophoto_preview=False,
        level=3,
    )
    execution_receipt_payload = executed_node_output.ui["astrophoto_result"][0]

    assert execution_receipt_payload["node_id"] == execution_node_identifier
    assert execution_receipt_payload["type"] == source_node_registration.declared_node_definition.node_type_identifier
    assert (1, cache_node_identifier) in node_result_store.node_states_by_identifier
    if cache_node_identifier != execution_node_identifier:
        assert (1, execution_node_identifier) not in node_result_store.node_states_by_identifier


@pytest.mark.parametrize(
    (
        "execution_node_identifier",
        "cache_node_identifier",
        "source_cache_node_identifier",
        "source_execution_node_identifier",
    ),
    [("1", "1", "2", "2"), ("12:34", "12.34", "12.35", "12:35")],
)
def test_non_native_receipt_preserves_execution_parents_and_cache_storage(
    tmp_path,
    execution_node_identifier,
    cache_node_identifier,
    source_cache_node_identifier,
    source_execution_node_identifier,
):
    source_node_registration, _, batch_node_registration = register_software_bundles(SDK_EXAMPLE_BUNDLE)
    node_result_store = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    for cache_node_id, node_registration_entry in (
        (source_cache_node_identifier, source_node_registration),
        (cache_node_identifier, batch_node_registration),
    ):
        attach_test_node_cache(
            node_result_store,
            1,
            cache_node_id,
            tmp_path,
            node_registration_entry.declared_node_definition.node_type_identifier,
        )
    source_node_publication = publish_fixture_frames(
        node_result_store, source_node_registration.declared_node_definition.node_type_identifier, source_cache_node_identifier,
    )
    source_frame_outputs = source_node_publication.resolve_output_port(SDK_FRAMES_OUTPUT)
    batch_node_parameters = {"image": source_frame_outputs, "factor": 4}
    batch_node_publication = run_node_operation(
        batch_node_registration,
        node_result_store,
        1,
        cache_node_identifier,
        batch_node_parameters,
        True,
    )
    execution_receipt_payload = build_execution_receipt(
        batch_node_registration,
        node_result_store,
        batch_node_publication,
        batch_node_parameters,
        execution_node_identifier=execution_node_identifier,
    )
    assert execution_receipt_payload["node_id"] == execution_node_identifier
    assert execution_receipt_payload["parents"]["image"] == [
        source_execution_node_identifier,
        source_node_publication.execution_result_references[0].result_publication_generation,
        "frames",
    ]
    assert batch_node_publication.execution_result_references[0].canvas_node_identifier == cache_node_identifier
    assert (1, cache_node_identifier) in node_result_store.node_states_by_identifier
    if cache_node_identifier != execution_node_identifier:
        assert (1, execution_node_identifier) not in node_result_store.node_states_by_identifier


@pytest.mark.parametrize(
    (
        "execution_node_identifier",
        "cache_node_identifier",
        "source_cache_node_identifier",
        "source_execution_node_identifier",
    ),
    [("1", "1", "2", "2"), ("12:34", "12.34", "12.35", "12:35")],
)
def test_native_image_execution_uses_execution_prompt_and_cache_storage(
    tmp_path,
    provide_fake_comfy_modules,
    execution_node_identifier,
    cache_node_identifier,
    source_cache_node_identifier,
    source_execution_node_identifier,
):
    from astrophoto.host.nodes.image import run_native_image_operation

    source_node_registration = build_native_test_registration("AstroPhotoSdkNativeSource", "Native Source")
    target_node_registration = build_native_test_registration("AstroPhotoSdkNativeTarget", "Native Target")
    node_result_store = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    attach_test_node_cache(
        node_result_store,
        1,
        source_cache_node_identifier,
        tmp_path,
        source_node_registration.declared_node_definition.node_type_identifier,
    )
    attach_test_node_cache(
        node_result_store,
        1,
        cache_node_identifier,
        tmp_path,
        target_node_registration.declared_node_definition.node_type_identifier,
    )
    input_image_tensor = build_fake_native_tensor(numpy.ones((1, 2, 2, 1), dtype=numpy.float32))
    published_source_reference = publish_native_tensor(
        node_result_store,
        1,
        source_cache_node_identifier,
        source_node_registration.declared_node_definition.node_type_identifier,
        input_image_tensor,
    )
    software_program_stub = SimpleNamespace(
        executable_file_path=Path("fake-program.exe"),
        is_program_current=lambda: True,
    )
    bound_application_instance = SimpleNamespace(
        software_registry_service=SimpleNamespace(
            get_software_program=lambda node_software_bundle: software_program_stub,
        ),
        registered_node_types=frozenset(
            {
                source_node_registration.declared_node_definition.node_type_identifier,
                target_node_registration.declared_node_definition.node_type_identifier,
            }
        ),
    )
    active_library_services = SimpleNamespace(
        canvas_result_cache=SimpleNamespace(node_result_store=node_result_store),
        library_media_runtime=None,
    )
    execution_prompt_workflow = {
        execution_node_identifier: {
            "class_type": target_node_registration.declared_node_definition.node_type_identifier,
            "inputs": {"image": [source_execution_node_identifier, 0]},
        },
        source_execution_node_identifier: {"class_type": source_node_registration.declared_node_definition.node_type_identifier},
    }
    native_node_output = run_native_image_operation(
        bound_application_instance,
        active_library_services,
        target_node_registration,
        1,
        execution_node_identifier,
        cache_node_identifier,
        False,
        {"image": input_image_tensor},
        execution_prompt_workflow,
        lambda: None,
    )
    execution_receipt_payload = native_node_output.ui["astrophoto_result"][0]
    assert execution_receipt_payload["node_id"] == execution_node_identifier
    assert execution_receipt_payload["parents"]["image"] == [
        source_execution_node_identifier,
        published_source_reference.result_publication_generation,
        "image",
    ]
    assert numpy.array_equal(
        native_node_output.values[0].numpy(),
        input_image_tensor.numpy(),
    )
    assert (1, cache_node_identifier) in node_result_store.node_states_by_identifier
    if cache_node_identifier != execution_node_identifier:
        assert (1, execution_node_identifier) not in node_result_store.node_states_by_identifier


def test_cached_frame_converts_to_comfy_image(tmp_path, provide_fake_comfy_modules):
    """Decode a leased grayscale array without mutating its storage."""
    from astrophoto.host.nodes.image import run_native_image_operation

    conversion_node_definition = replace(
        MATRIX_SOURCE_DEFINITION,
        node_type_identifier="TestToComfyImage",
        resource_action_kind="to_image",
        resource_execution_callback=lambda resource_node_context, supplied_parameter_values: resource_node_context.convert_to_comfy_image(
            supplied_parameter_values["image"]
        ),
        declared_input_ports=(NodeInputPort.create_image_input("image", port_display_label=LocalizedTextValue("Image", "图像")),),
    )
    conversion_node_registration = register_software_bundles(
        replace(SDK_EXAMPLE_BUNDLE, declared_node_definitions=(conversion_node_definition,))
    )[0]
    node_result_store = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    attach_test_node_cache(node_result_store, 1, "1", tmp_path, "Source")
    attach_test_node_cache(node_result_store, 1, "2", tmp_path, "TestToComfyImage")
    source_pixel_values = numpy.array([[0, 32768, 65535]], dtype=numpy.uint16)
    with node_result_store.begin_result_stage(1, "1", "output", (), 1024, registered_node_type="Source") as source_result_stage:
        staged_frame_path = source_result_stage.staged_result_store.allocate_output_file_path("image", "input.zarr")
        write_image_directory(staged_frame_path, source_pixel_values, None)
        source_result_stage.result_metadata_by_port["image"] = PublishedResultMetadata()
        source_node_reference = source_result_stage.create_node_reference("image")
    active_library_services = SimpleNamespace(canvas_result_cache=SimpleNamespace(node_result_store=node_result_store), library_media_runtime=None)
    converted_node_output = run_native_image_operation(
        SimpleNamespace(), active_library_services, conversion_node_registration, 1, "2", "2", False,
        {"image": source_node_reference}, {}, lambda: None,
    )
    expected_image_pixels = numpy.repeat((source_pixel_values / 65535).astype(numpy.float32)[None, :, :, None], 3, axis=-1)
    numpy.testing.assert_array_equal(converted_node_output.values[0].numpy(), expected_image_pixels, strict=True)
    assert converted_node_output.ui["astrophoto_result"][0]["parents"]["image"][0] == "1"


def test_native_matrix_uses_registered_file_and_rechecks_revision(tmp_path, provide_fake_comfy_modules):
    """Read an authorized Zarr image through the native adapter and reject a revision change during the read."""
    from astrophoto.host.nodes.image import run_native_image_operation

    matrix_source_registration = register_software_bundles(
        replace(SDK_EXAMPLE_BUNDLE, declared_node_definitions=(MATRIX_SOURCE_DEFINITION,))
    )[0]
    node_result_store = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    attach_test_node_cache(node_result_store, 1, "1", tmp_path, MATRIX_SOURCE_DEFINITION.node_type_identifier)
    source_matrix_path = tmp_path / "source.zarr"
    unsigned_pixel_codes = numpy.array([[0, 32768, 65535]], dtype=numpy.uint16)
    source_image_identity = write_image_directory(source_matrix_path, unsigned_pixel_codes, None)
    authorized_source_file = AuthorizedSourceFile(source_matrix_path, source_image_identity, is_managed_source=True)
    bound_application_instance = SimpleNamespace(
        effective_runtime_settings=SimpleNamespace(runtime_system_settings=RuntimeSystemSettings())
    )
    active_library_services = SimpleNamespace(
        canvas_result_cache=SimpleNamespace(node_result_store=node_result_store), library_media_runtime=object()
    )

    def run_matrix_source():
        """Execute the same matrix selection through the host publication boundary."""
        return run_native_image_operation(
            bound_application_instance,
            active_library_services,
            matrix_source_registration,
            1,
            "1",
            "1",
            False,
            {"source": "asset:test:3"},
            {},
            lambda: None,
        )

    original_source_record = (1, 7, authorized_source_file)
    changed_source_record = (2, 7, authorized_source_file)
    with patch(
        "astrophoto.host.nodes.image.resolve_matrix_source_record",
        side_effect=[original_source_record, original_source_record, original_source_record, changed_source_record],
    ):
        published_image_output = run_matrix_source()
        with pytest.raises(RuntimeError, match="Source changed"):
            run_matrix_source()
    published_image_pixels = published_image_output.values[0].numpy()
    assert published_image_pixels.dtype == numpy.float32
    assert published_image_pixels.flags.c_contiguous
    expected_gray_pixels = (unsigned_pixel_codes / 65535).astype(numpy.float32)
    expected_rgb_pixels = numpy.repeat(expected_gray_pixels[None, :, :, None], 3, axis=-1)
    numpy.testing.assert_array_equal(published_image_pixels, expected_rgb_pixels, strict=True)
    numpy.testing.assert_array_equal(read_image_array(source_matrix_path, source_image_identity)[:, :, 0], unsigned_pixel_codes)


@pytest.mark.parametrize(
    ("target_canvas_identifier", "upstream_execution_node_identifier", "upstream_cache_node_identifier"),
    [(1, "1", "1"), (2, "12:34", "12.34")],
)
def test_preview_target_resolves_execution_prompt_to_cache_reference(
    tmp_path,
    monkeypatch,
    provide_fake_comfy_modules,
    target_canvas_identifier,
    upstream_execution_node_identifier,
    upstream_cache_node_identifier,
):
    from astrophoto.host.nodes.preview import build_preview_target_node

    node_result_store = NodeResultStore(RuntimeCacheSettings(minimum_free_bytes=0))
    registered_node_type = "AstroPhotoSdkPreviewSource"
    attach_test_node_cache(
        node_result_store,
        target_canvas_identifier,
        upstream_cache_node_identifier,
        tmp_path,
        registered_node_type,
    )
    input_image_tensor = build_fake_native_tensor(numpy.ones((1, 2, 2, 1), dtype=numpy.float32))
    published_source_reference = publish_native_tensor(
        node_result_store,
        target_canvas_identifier,
        upstream_cache_node_identifier,
        registered_node_type,
        input_image_tensor,
    )
    preview_target_node = build_preview_target_node(
        SimpleNamespace(canvas_result_cache=SimpleNamespace(node_result_store=node_result_store))
    )
    monkeypatch.setattr(
        preview_target_node,
        "hidden",
        SimpleNamespace(
            unique_id="preview_sink_node",
            prompt={
                "preview_sink_node": {
                    "inputs": {"image": [upstream_execution_node_identifier, 0]},
                },
                upstream_execution_node_identifier: {"class_type": registered_node_type},
            },
        ),
        raising=False,
    )
    preview_target_output = preview_target_node.execute(
        image=input_image_tensor,
        canvas_id=target_canvas_identifier,
    )
    assert preview_target_output.ui == {"generation": [published_source_reference.result_publication_generation]}


@pytest.mark.parametrize(
    ("execution_node_identifier", "cache_node_identifier"),
    [("1", "1"), ("12:34", "12.34")],
)
def test_http_node_result_reference_accepts_cache_node_identifier(
    execution_node_identifier,
    cache_node_identifier,
):
    node_result_reference_payload = {
        "canvas_id": 1,
        "node_id": cache_node_identifier,
        "generation": 1,
        "port": "image",
    }
    node_result_reference_model = PublishedResultReference.model_validate(node_result_reference_payload)
    assert node_result_reference_model.canvas_node_identifier == cache_node_identifier
    if cache_node_identifier != execution_node_identifier:
        with pytest.raises(ValidationError):
            PublishedResultReference.model_validate(
                {
                    **node_result_reference_payload,
                    "node_id": execution_node_identifier,
                }
            )


@pytest.mark.parametrize(
    ("execution_node_identifier", "expected_cache_node_identifier"),
    [("1", "1"), ("12:34", "12.34")],
)
def test_import_task_event_uses_frontend_cache_node_identifier(
    provide_fake_comfy_modules,
    execution_node_identifier,
    expected_cache_node_identifier,
):
    import astrophoto.host.nodes.factory as host_factory_module

    resource_node_registration = register_software_bundles(
        SoftwareBundleDefinition(
            "resource-fixture",
            LocalizedTextValue("Resource", "资源"),
            LocalizedTextValue("Resource", "资源"),
            (IMPORT_TEST_DEFINITION,),
        )
    )[0]

    service_binding_stub = SimpleNamespace(
        active_library_services=SimpleNamespace(
            canvas_result_cache=SimpleNamespace(node_result_store=object()),
            library_media_runtime=object(),
        )
    )
    bound_application_instance = SimpleNamespace(
        software_registry_service=SimpleNamespace(is_software_enabled=lambda node_software_bundle: True),
        application_runtime_context=SimpleNamespace(is_trusted_local_host=True),
        library_storage_manager=SimpleNamespace(
            acquire_library_service_binding=lambda: nullcontext(service_binding_stub),
        ),
    )
    import_node_class = host_factory_module.build_host_node_adapter(
        bound_application_instance,
        resource_node_registration,
    )
    import_node_class.hidden = SimpleNamespace(unique_id=execution_node_identifier, prompt={})
    import_node_output = import_node_class.execute(
        astrophoto_canvas_id=1,
        astrophoto_preview=False,
        source="C:/local-source",
    )
    assert import_node_output.ui == {
        "astrophoto_import_task": [
            {
                "id": 77,
                "canvas_id": 1,
                "node_id": expected_cache_node_identifier,
            }
        ]
    }
