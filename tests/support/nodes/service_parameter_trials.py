"""Build native image trial records for node preview service tests."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy
from numpy.typing import NDArray

from astrophoto.core.config.system import RuntimeCacheSettings
from astrophoto.services.nodes.cache import (
    CanvasCacheNodeRecord,
    CanvasCacheSnapshotRecord,
    CanvasResultCache,
)
from astrophoto.services.nodes.results import (
    ImageParameterTrialRecord,
    PublishedNodeReference,
    PublishedResultMetadata,
)


def publish_native_record(
    node_result_store: Any,
    target_canvas_id: int,
    canvas_node_id: str,
    native_tensor_values: NDArray[numpy.float32],
    image_trial_record: ImageParameterTrialRecord | None = None,
) -> PublishedNodeReference:
    """Publish one native preview tensor and return its public reference.

    Args:
        node_result_store: Result store that owns the publication lease.
        target_canvas_id: Canvas identifier used by the host node.
        canvas_node_id: ComfyUI node identifier within that canvas.
        native_tensor_values: Native image tensor in batch-first layout.
        image_trial_record: Optional trial recipe attached to the publication.

    Returns:
        Reference to the published native image generation.
    """
    native_tensor_proxy = SimpleNamespace(detach=lambda: SimpleNamespace(numpy=lambda: native_tensor_values))
    parent_result_reference = image_trial_record.source_node_reference if image_trial_record is not None else None
    with node_result_store.open_native_image_writer(target_canvas_id, canvas_node_id, "preview", "Test") as (_, publish_image_callback):
        return publish_image_callback(
            "image",
            native_tensor_proxy,
            PublishedResultMetadata(),
            parent_result_reference,
            image_trial_record=image_trial_record,
        )


def build_native_trial_environment(storage_root_path: Path, image_backend_callable: Any) -> SimpleNamespace:
    """Create a real cache and native image trial fixture for service tests.

    Args:
        storage_root_path: Temporary directory that owns the disposable cache.
        image_backend_callable: Backend invoked for each parameter variant.

    Returns:
        Namespace containing the cache, software state, and published references.
    """
    canvas_cache_service = CanvasResultCache(storage_root_path, RuntimeCacheSettings(minimum_free_bytes=0))
    canvas_cache_service.start_canvas_cache(frozenset({"Test"}))
    canvas_cache_service.sync_canvas_cache(
        CanvasCacheSnapshotRecord(
            canvas="grid",
            nodes=[
                CanvasCacheNodeRecord(id="1", name="Test", type="Test"),
                CanvasCacheNodeRecord(id="2", name="Test", type="Test"),
            ],
        )
    )
    source_pixel_values = numpy.full((1, 6, 8, 3), 0.1, dtype=numpy.float32)
    parameter_field_records = [
        SimpleNamespace(
            declared_parameter_identifier="gain",
            default_parameter_value=2.0,
            minimum_allowed_value=1.0,
            maximum_allowed_value=5.0,
        ),
        SimpleNamespace(
            declared_parameter_identifier="linked",
            default_parameter_value=True,
            minimum_allowed_value=None,
            maximum_allowed_value=None,
        ),
    ]
    node_entry_registration = SimpleNamespace(
        declared_node_definition=SimpleNamespace(
            declared_parameter_descriptors=parameter_field_records,
            image_backend_callback=image_backend_callable,
        ),
        software_bundle_definition=object(),
    )
    parent_result_reference = publish_native_record(
        canvas_cache_service.node_result_store,
        1,
        "1",
        source_pixel_values,
    )
    image_trial_record = ImageParameterTrialRecord(
        node_entry_registration,
        parent_result_reference,
        {"gain": 2.0, "linked": True},
    )
    current_image_reference = publish_native_record(
        canvas_cache_service.node_result_store,
        1,
        "2",
        source_pixel_values * 2,
        image_trial_record=image_trial_record,
    )
    external_program_record = SimpleNamespace(is_program_current=lambda: True, executable_file_path=storage_root_path)
    software_enabled_state = {"enabled": True}
    software_control_service = SimpleNamespace(
        is_software_enabled=lambda registered_software_bundle: software_enabled_state["enabled"],
        get_software_program=lambda registered_software_bundle: external_program_record,
    )
    return SimpleNamespace(
        canvas_cache_service=canvas_cache_service,
        current_image_reference=current_image_reference,
        node_result_store=canvas_cache_service.node_result_store,
        software_control_service=software_control_service,
        software_enabled_state=software_enabled_state,
        source_pixel_values=source_pixel_values,
    )
