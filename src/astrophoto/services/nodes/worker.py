"""Dispatch trusted pixel operations using the application's managed worker transport."""

from collections.abc import Callable
from contextlib import AbstractContextManager, contextmanager
from dataclasses import replace
from pathlib import Path

from ...core.config.preferences import RuntimePreviewSettings
from ...core.resource_budget import ExecutionResourceRequest
from ...core.resource_lifecycle import open_resource_allocation
from ...storage.media.identity import MediaFileIdentity
from ...storage.nodes.matrices import write_node_image_from_zarr
from ...storage.workers.pool import WORKER_STARTUP_BYTES
from ..media.pixels import PixelFrameBuffer
from ..resources.manager import RuntimeResourceManager


def run_node_compute_request(
    runtime_resource_manager: RuntimeResourceManager,
    execution_resource_request: ExecutionResourceRequest,
    worker_request_payload: dict,
    cancellation_check_callback: Callable[[],None] | None = None,
    input_scope_provider: Callable[[],AbstractContextManager] | None = None,
) -> dict:
    """Hold one shared reservation through the child receipt. Never retry a write.

    Args:
        runtime_resource_manager: Application-owned process pool and controller.
        execution_resource_request: Peak growth excluding cold start.
        worker_request_payload: Service-authorized paths and operation parameters.
        cancellation_check_callback: Check before dispatch and before accepting results.
        input_scope_provider: Pin authoritative inputs only after admission.
    """
    def validate_compute_grant(resource_grant_kind: str, requested_growth_bytes: int) -> None:
        """Reject protocol confusion with storage operations.

        Args:
            resource_grant_kind: Unexpected authorization type.
            requested_growth_bytes: Untrusted requested size.
        """
        raise ValueError("Unexpected compute grant")

    @contextmanager
    def open_compute_scope(process_execution_generation: int | None):
        """Charge process startup only on cold dispatch.

        Args:
            process_execution_generation: Existing idle child or absent.
        """
        with runtime_resource_manager.open_execution_scope(replace(execution_resource_request,is_process_required=True,
            requested_growth_bytes=execution_resource_request.requested_growth_bytes+(WORKER_STARTUP_BYTES if process_execution_generation is None else 0)),
            cancellation_check_callback,process_execution_generation=process_execution_generation):
            if input_scope_provider:
                with input_scope_provider():
                    yield
            else:
                yield

    compute_worker_receipt = runtime_resource_manager.compute_worker_pool.run_storage_request(
        worker_request_payload,validate_compute_grant,open_compute_scope)
    if cancellation_check_callback:
        cancellation_check_callback()
    if compute_worker_receipt.get("error") == "full":
        import errno
        raise OSError(errno.ENOSPC,"No space for node output")
    if compute_worker_receipt.get("error"):
        raise RuntimeError("Pixel worker failed: "+compute_worker_receipt["reason"])
    return compute_worker_receipt


def read_display_receipt(compute_worker_receipt: dict) -> PixelFrameBuffer:
    """Validate the byte layout before handing the display to the host.

    Args:
        compute_worker_receipt: Completed worker response with packed display bytes.
    """
    display_width_pixels,display_height_pixels,image_channel_count = compute_worker_receipt["shape"]
    if image_channel_count not in (1,3) or min(display_width_pixels,display_height_pixels)<=0 or len(compute_worker_receipt["pixels"])!=display_width_pixels*display_height_pixels*image_channel_count:
        raise ValueError("Invalid display layout")
    return PixelFrameBuffer(display_width_pixels,display_height_pixels,image_channel_count,compute_worker_receipt["pixels"])


def run_pixel_request(worker_request_payload: dict) -> tuple[dict, memoryview | bytes | None]:
    """Run one fixed operation in a managed child, with no database access.

    Args:
        worker_request_payload: Trusted job description from the owning service.
    """
    source_image_path = Path(worker_request_payload["source"])
    if worker_request_payload["action"] == "render_region":
        from .preview.display import _read_pixel_planes, _render_display_region
        from .preview.frames import open_display_frame
        from .preview.stretch import ChannelStretchParameters
        from .working_fits import FitsSampleScaleProcessor

        with open_display_frame(source_image_path) as mapped_display_frame:
            rendered_display_pixels = _render_display_region(_read_pixel_planes(mapped_display_frame),
                tuple(ChannelStretchParameters(**channel_curve_values) for channel_curve_values in worker_request_payload["curves"]),
                FitsSampleScaleProcessor(**worker_request_payload["scale"]),tuple(worker_request_payload["dimensions"]),
                tuple(worker_request_payload["bounds"]))
            return {"pixel_bytes":rendered_display_pixels.nbytes},memoryview(rendered_display_pixels).cast("B")

    source_file_identity = MediaFileIdentity.decode_file_identity(worker_request_payload["fingerprint"])
    if worker_request_payload["action"] == "decode_source":
        write_node_image_from_zarr(Path(worker_request_payload["destination"]),source_image_path,source_file_identity)
        return {},None
    if worker_request_payload["action"] != "asset_display":
        raise ValueError("Unknown compute action")
    from ...storage.matrices import read_image_array
    from ..media.preview import render_asset_preview

    source_image_pixels = read_image_array(source_image_path,source_file_identity)
    with open_resource_allocation("memory",source_image_pixels.nbytes):
        preview_display_frame = render_asset_preview(source_image_pixels,RuntimePreviewSettings(**worker_request_payload["settings"]))
        del source_image_pixels
    return {"shape":[preview_display_frame.image_width_pixels,preview_display_frame.image_height_pixels,preview_display_frame.image_channel_count],
            "pixel_bytes":len(preview_display_frame.packed_pixel_bytes)},preview_display_frame.packed_pixel_bytes
