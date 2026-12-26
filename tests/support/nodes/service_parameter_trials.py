"""Build borrowed native image inputs and trial records for node preview tests."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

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
    NodeResultStore,
    PublishedNodeReference,
    PublishedResultMetadata,
)


def build_native_tensor_proxy(native_pixel_values: NDArray[numpy.float32]) -> SimpleNamespace:
    """Expose the same borrowed BHWC array through the preview's tensor interface.

    Args:
        native_pixel_values: CPU image samples owned by the test.
    """
    return SimpleNamespace(detach=lambda: SimpleNamespace(numpy=lambda: native_pixel_values))


def publish_native_record(
    node_result_store: NodeResultStore,
    target_canvas_id: int,
    canvas_node_id: str,
    native_tensor_values: NDArray[numpy.float32],
    image_trial_record: ImageParameterTrialRecord | None = None,
    *,
    display_value_bounds: tuple[float, float] | None = None,
) -> PublishedNodeReference:
    """Publish one native preview tensor and return its public reference.

    Args:
        node_result_store: Result store that owns the publication lease.
        target_canvas_id: Canvas identifier used by the host node.
        canvas_node_id: ComfyUI node identifier within that canvas.
        native_tensor_values: Native image tensor in batch-first layout.
        image_trial_record: Optional trial recipe attached to the publication.
        display_value_bounds: Explicit display range for this publication, if provided.

    Returns:
        Reference to the published native image generation.
    """
    native_tensor_proxy = build_native_tensor_proxy(native_tensor_values)
    parent_result_reference = image_trial_record.source_node_reference if image_trial_record is not None else None
    with node_result_store.open_native_image_writer(target_canvas_id, canvas_node_id, "preview", "Test") as (_, publish_image_callback):
        return publish_image_callback(
            "image",
            native_tensor_proxy,
            PublishedResultMetadata(display_value_bounds=display_value_bounds),
            parent_result_reference,
            image_trial_record=image_trial_record,
        )


@contextmanager
def open_native_trial_environment(
    storage_root_path: Path,
    image_backend_callback: Callable[..., NDArray[numpy.float32]],
    *,
    is_search_trial: bool = False,
    minimum_gain_value: float = 1.0,
) -> Iterator[SimpleNamespace]:
    """Own a real cache with an upstream image and a published native trial.

    Args:
        storage_root_path: Temporary directory that owns the disposable cache.
        image_backend_callback: Backend invoked for each parameter variant.
        is_search_trial: Use the two guided search controls instead of a gain control.
        minimum_gain_value: Lower bound for manual gain changes.

    Yields:
        Namespace containing the cache, software state, and published references.
    """
    source_pixel_values = numpy.full((1, 6, 8, 3), 0.1, dtype=numpy.float32)
    published_parameter_values = (
        {"shadowsclip": -10.0, "targetbg": 1.0, "linked": True} if is_search_trial else {"gain": 2.0, "linked": True}
    )
    parameter_field_records = [
        SimpleNamespace(
            declared_parameter_identifier=parameter_field_name,
            default_parameter_value=default_parameter_value,
            minimum_allowed_value=minimum_gain_value if parameter_field_name == "gain" else None,
            maximum_allowed_value=5.0 if parameter_field_name == "gain" else None,
        )
        for parameter_field_name, default_parameter_value in published_parameter_values.items()
    ]
    node_entry_registration = SimpleNamespace(
        declared_node_definition=SimpleNamespace(
            declared_parameter_descriptors=parameter_field_records,
            image_backend_callback=image_backend_callback,
        ),
        software_bundle_definition=object(),
    )
    external_program_record = SimpleNamespace(is_program_current=lambda: True, executable_file_path=storage_root_path)
    software_enabled_state = {"enabled": True}
    software_control_service = SimpleNamespace(
        is_software_enabled=lambda registered_software_bundle: software_enabled_state["enabled"],
        get_software_program=lambda registered_software_bundle: external_program_record,
    )
    canvas_cache_service = CanvasResultCache(storage_root_path, RuntimeCacheSettings(minimum_free_bytes=0))
    canvas_cache_service.start_canvas_cache(frozenset({"Test"}))
    try:
        canvas_cache_service.sync_canvas_cache(
            CanvasCacheSnapshotRecord(
                canvas="grid",
                nodes=[CanvasCacheNodeRecord(id=canvas_node_id, name="Test", type="Test") for canvas_node_id in ("1", "2")],
            )
        )
        node_result_store = canvas_cache_service.node_result_store
        parent_result_reference = publish_native_record(node_result_store, 1, "1", source_pixel_values)
        current_image_reference = publish_native_record(
            node_result_store,
            1,
            "2",
            source_pixel_values * 2,
            image_trial_record=ImageParameterTrialRecord(node_entry_registration, parent_result_reference, published_parameter_values),
        )
        yield SimpleNamespace(
            canvas_cache_service=canvas_cache_service,
            parent_result_reference=parent_result_reference,
            current_image_reference=current_image_reference,
            node_result_store=node_result_store,
            software_control_service=software_control_service,
            software_enabled_state=software_enabled_state,
            source_pixel_values=source_pixel_values,
        )
    finally:
        canvas_cache_service.close_canvas_cache()
