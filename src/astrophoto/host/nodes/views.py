"""Project SDK bindings and result references into native ComfyUI metadata."""

from typing import Any

from ...nodes import Input, NumberField, Output, PointsSelector, Preview, RectSelector, RegionsSelector, Registration, Slider
from ...nodes.declarations.components import Control, Select
from ...services.nodes.execution import PublishedNodeExecutionResult
from ...services.nodes.results import NodeResultStore, PublishedNodeReference


def view_schema(entry: Registration) -> dict[str, Any]:
    node = entry.node
    inputs, outputs = entry.inputs, entry.outputs
    components = entry.components
    views = [c for c in components if isinstance(c, Preview)]
    bindings = {c.bind: c for c in components if not isinstance(c, Preview)}

    def source(port: Input[Any] | Output) -> dict[str, Any]:
        if isinstance(port, Input):
            index = node.inputs.index(port)
            kind, direction = inputs[index].kind, "input"
        else:
            index = node.outputs.index(port)
            kind, direction = outputs[index].kind, "output"
        return {"direction": direction, "port": port.id, "slot": index, "sequence": kind in ("sequence", "folder")}

    viewers = [
        {"id": str(i), "sources": [source(p) for p in v.sources], "default": v.sources.index(v.default)} for i, v in enumerate(views)
    ]
    for view, viewer in zip(views, viewers, strict=True):
        if view.linear_display:
            viewer["linearDisplay"] = True
    if node.resource == "select":
        for viewer in viewers:
            viewer["compareInputs"] = False
    controls: list[dict[str, Any]] = []
    for p in node.parameters:
        control = bindings.get(p)
        kind = "number"
        if p.resource:
            kind = p.resource
        elif p.geometry:
            kind = p.geometry
        elif p.options:
            kind = "select"
        elif isinstance(p.default, bool):
            kind = "toggle"
        elif isinstance(control, Slider) or (not isinstance(control, NumberField) and p.min is not None and p.max is not None):
            kind = "slider"
        spec: dict[str, Any] = {"id": p.id, "kind": kind}
        if isinstance(control, Control):
            if control.group:
                spec["group"] = {"en": control.group.en, "zh": control.group.zh}
            if isinstance(control, Select):
                if control.labels:
                    spec["optionLabels"] = [
                        {"value": value, "en": label.en, "zh": label.zh} for value, label in zip(p.options, control.labels, strict=True)
                    ]
                if control.segmented:
                    spec["segmented"] = True
            if control.advanced:
                spec["advanced"] = True
            if control.visible_when:
                selector, options = control.visible_when
                spec["visibleWhen"] = {"field": selector.id, "values": list(options)}
        if p.resource and p.relative_to:
            spec["relativeTo"] = p.relative_to.id
        if isinstance(control, (RectSelector, PointsSelector, RegionsSelector)) and p.relative_to:
            spec.update(view=str(views.index(control.view)), relativeTo=p.relative_to.id)
            if isinstance(control, RegionsSelector):
                spec["regions"] = {
                    "grid": control.grid.id if control.grid else None,
                    "defaultSize": list(control.default_size),
                    "overrides": {key: field.id for key, field in control.overrides},
                    "indicators": [field.id for field in control.indicators],
                }
                if control.auto_filter:
                    spec["regions"]["autoFilter"] = control.auto_filter.id
            if isinstance(control, RectSelector) and control.crop_output:
                spec["cropOutput"] = control.crop_output.id
        controls.append(spec)
    layout: dict[str, Any] = {"viewers": viewers, "controls": controls, "inputs": [field.id for field in inputs]}
    if node.resource:
        layout["dynamicInputs"] = [field.id for field in inputs if field.prefix]
        layout["importSink"] = node.resource in ("collect_image", "collect_folder")
    if entry.batch and node.execution:
        layout["batch"] = node.execution.source.id
    return layout


def receipt(
    entry: Registration, results: NodeResultStore, publication: PublishedNodeExecutionResult, supplied: dict[str, Any]
) -> dict[str, Any]:
    """One small record per port, even for a long sequence."""
    ref = publication.execution_result_references[0]
    first_info = results.read_result_metadata(ref)
    ports = []
    for port in entry.outputs:
        value = publication.resolve_output_port(port)
        item = value[0] if isinstance(value, tuple) else value
        count = results.read_result_metadata(item).member_frame_count if isinstance(value, tuple) else 1
        slot: dict[str, Any] = {"id": port.id, "count": count, "sequence": isinstance(value, tuple)}
        if not isinstance(value, tuple) and (results.read_result_metadata(item).display_file_name or "").lower().endswith(".ser"):
            slot["previewable"] = False
        if isinstance(value, tuple) and len(value) < count:
            slot["frame"] = int(item.output_port_identifier.rsplit(".", 1)[1])
        ports.append(slot)
    parents = {}
    slots = {}
    for field in entry.inputs:
        raw = supplied.get(field.id)
        if field.prefix and isinstance(raw, dict):
            slots.update({f"{field.id}.{key}": value for key, value in raw.items()})
        else:
            slots[field.id] = raw
    for field_id, raw in slots.items():
        first = raw[0] if isinstance(raw, tuple) else raw
        if isinstance(first, PublishedNodeReference):
            parents[field_id] = [
                first.canvas_node_identifier,
                first.result_publication_generation,
                first.output_port_identifier.split(".")[0],
            ]
    data: dict[str, Any] = {
        "canvas_id": ref.target_canvas_identifier,
        "node_id": ref.canvas_node_identifier,
        "generation": ref.result_publication_generation,
        "kind": publication.result_publication_kind,
        "trial": supplied.get("astrophoto_preview", False),
        "type": entry.node.node_id,
        "ports": ports,
        "parents": parents,
        "parameters": {p.id: supplied.get(p.id, p.default) for p in entry.node.parameters},
    }
    if first_info.measured_region_reports:
        data["region_report"] = list(first_info.measured_region_reports)
    if first_info.sampling_pixel_dimensions is not None:
        data["sampling_size"] = first_info.sampling_pixel_dimensions
    return data
