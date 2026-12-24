"""Observe or refresh an AstroPhoto node in the selected live workflow."""

from functools import partial
from typing import TYPE_CHECKING, cast

from pydantic import TypeAdapter

from ...schemas.common import InputModel
from ...schemas.node_preview import (
    CompareParameters,
    ComparePreview,
    CropPreview,
    FullPreview,
    InspectPreview,
    NodeResultReference,
    PreviewResult,
    RefreshPreview,
)
from ...schemas.workflow import Result
from ...services.nodes.preview.observation import render_published_preview
from ...services.nodes.preview.trials import InvalidVariantParameterError, compare_node_parameters
from ...services.nodes.results import PublishedNodeReference
from ..discovery import ImageReply, Operation

if TYPE_CHECKING:
    from ...app import Application
    from ...services import LibraryServiceRegistry

CATEGORY = "node_preview"
DESCRIPTION = "View cached node images or explicitly request a ComfyUI preview. Find node IDs in workflow."
_SOURCES = TypeAdapter(list[NodeResultReference])


def operations(app: "Application[LibraryServiceRegistry]") -> list[Operation[InputModel]]:
    bridge = app.workflow
    if bridge is None:
        return []

    def available() -> bool:
        return app.runtime.trusted_local and not app.stopping

    def execute(name: str, request: InputModel) -> Result | PreviewResult | ImageReply:
        """Dispatch a bound preview request and report unavailable cache state."""
        if not app.cache_available:
            return PreviewResult(ok=False, error="CACHE_UNAVAILABLE")
        public = cast(RefreshPreview | ComparePreview, request)
        lookup = request
        if isinstance(request, CompareParameters):
            lookup = FullPreview(**request.model_dump(exclude={"variants", "search"}))
            name = "get_preview"
        resolved = bridge.dispatch_workflow_request(name, lookup)
        if not resolved.ok or name == "refresh_preview":
            return PreviewResult(ok=resolved.ok, data=resolved.data, error=resolved.error)
        sources = _SOURCES.validate_python(resolved.data.get("sources"))
        expected = (public.before, public.after) if isinstance(public, ComparePreview) else (public,)
        if len(sources) != len(expected) or len({source.canvas_id for source in sources}) != 1:
            return PreviewResult(ok=False, error="PREVIEW_UNAVAILABLE")
        if any(
            source.node_id != str(target.node_id)
            or (target.port is not None and source.port not in (target.port, f"{target.port}.{target.frame}"))
            or (target.expected_generation is not None and source.generation != target.expected_generation)
            for source, target in zip(sources, expected, strict=True)
        ):
            return PreviewResult(ok=False, error="PREVIEW_STALE")
        refs = [PublishedNodeReference(source.canvas_id, source.node_id, source.generation, source.port) for source in sources]
        display = cast(FullPreview | ComparePreview, request)
        try:
            if isinstance(request, CompareParameters):
                png, data = compare_node_parameters(app.node_cache.node_result_store, app.software, refs[0], request, lambda: app.stopping)
                latest = bridge.dispatch_workflow_request(name, lookup)
                if not latest.ok or latest.data.get("sources") != resolved.data.get("sources"):
                    return PreviewResult(ok=False, error="PREVIEW_STALE")
                return ImageReply(png, PreviewResult(ok=True, data=data, stretch=request.stretch, stretch_scope=request.stretch_scope))
            png, images = render_published_preview(app.node_cache.node_result_store, refs, display)
        except InvalidVariantParameterError as exc:
            return PreviewResult(
                ok=False,
                error="INVALID_PARAMETER",
                data={
                    "variant": exc.variant_ordinal_index,
                    "field": exc.invalid_parameter_identifier,
                },
            )
        except (KeyError, OSError, RuntimeError):
            return PreviewResult(ok=False, error="PREVIEW_UNAVAILABLE")
        except ValueError as exc:
            code = str(exc)
            if code not in ("PREVIEW_GEOMETRY_MISMATCH", "PREVIEW_CHANNEL_MISMATCH"):
                code = "PREVIEW_UNSUPPORTED"
            return PreviewResult(ok=False, error=code)
        return ImageReply(
            png,
            PreviewResult(
                ok=True,
                images=images,
                stretch=display.stretch,
                stretch_scope=display.stretch_scope,
                scale=display.scale if isinstance(display, (ComparePreview, CropPreview)) else None,
            ),
        )

    operations = [
        Operation(
            name=name,
            category=CATEGORY,
            parameters=model,
            output=PreviewResult,
            execute=partial(execute, name),
            description=description,
            read_only=name != "refresh_preview",
            visible=available,
            allowed=available,
            raw_fields=frozenset({"after"}) if model is ComparePreview else frozenset(),
        )
        for name, model, description in (
            ("get_preview", FullPreview, "View a cached output as a full PNG. Use the returned generation to pin subsequent views."),
            (
                "crop_preview",
                CropPreview,
                "View a rectangular region. Center is normalized from the top left. Native preserves cache pixels.",
            ),
            ("inspect_preview", InspectPreview, "Inspect center and corners or a 3×3 grid from the same cached output."),
            ("compare_preview", ComparePreview, "Compare cached outputs side by side. Matched uses the same field and display scale."),
            ("refresh_preview", RefreshPreview, "Explicitly request a preview on the active tab. Poll read operations while it runs."),
        )
    ]
    if app.image_demo:
        operations.append(
            Operation(
                name="compare_parameters",
                category=CATEGORY,
                parameters=CompareParameters,
                output=PreviewResult,
                execute=partial(execute, "compare_parameters"),
                description=(
                    "Compare 1–10 parameter sets on a current native IMAGE preview. Returns one labelled PNG grid "
                    "with original input, current output and trials. Use variants or Auto Stretch search={} "
                    "then pass ranked leaders and finalists with expected_generation. Does not edit the canvas."
                ),
                read_only=False,
                visible=available,
                allowed=available,
                raw_fields=frozenset({"variants", "search"}),
            )
        )
    return operations
