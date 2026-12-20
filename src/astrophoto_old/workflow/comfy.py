"""Materialize a registered AstroPhoto node as a ComfyUI V3 class."""

from __future__ import annotations

from comfy_api.latest import io

from ..core.errors import StorageError
from ..host.node_diagnostics import core_failure_for_host, execute_with_diagnostics
from ..host.scientific_node import ScientificNode
from .components import Slider
from .definition import Input, MultiInput, Parameter
from .execution.extract_failures import extract_failure_for_host
from .execution.executor import execute_node
from .registry import Registration


def build_node_type(entry: Registration) -> type[io.ComfyNode]:
    """Keep UI component declarations separate from native sockets and widgets."""
    node = entry.node

    class DeclaredNode(ScientificNode, io.ComfyNode):
        astrophoto_registration = entry

        @classmethod
        def define_schema(cls) -> io.Schema:
            """Build fresh native descriptors because the host finalizes them in place."""
            inputs = [_wired_input(port, entry) for port in node.inputs]
            sliders = {control.bind for control in node.components or () if isinstance(control, Slider)}
            inputs.extend(_parameter_input(param, sliders) for param in node.parameters)
            if entry.batch:
                inputs.append(io.Combo.Input("on_error", options=list(node.execution.error_modes), default=node.execution.on_error, optional=True))
            hidden = [getattr(io.Hidden, name) for name in node.hidden]
            if io.Hidden.unique_id not in hidden:
                hidden.append(io.Hidden.unique_id)
            if any(port.generated for port in node.outputs):
                inputs.append(io.String.Input("astrophoto_result_scope", default="", optional=True, socketless=True))
                if io.Hidden.extra_pnginfo not in hidden:
                    hidden.append(io.Hidden.extra_pnginfo)
            inputs.extend(_wired_input(port, entry) for port in node.extra_inputs)
            outputs = [
                _port_type(entry.port_type(port)).Output(id=port.id, display_name=port.display_name, tooltip=port.description)
                for port in node.outputs
            ]
            return io.Schema(
                node_id=entry.node_id,
                display_name=entry.title("en"),
                description=node.description,
                category=node.category,
                inputs=inputs,
                outputs=outputs,
                hidden=hidden,
                search_aliases=list(node.search_aliases),
                is_output_node=node.is_output_node,
                # ComfyUI otherwise omits a cached producer's FITS receipt from the next job.
                has_intermediate_output=any(port.generated and entry.port_type(port) == "IMAGE_PATH" for port in node.outputs),
                not_idempotent=node.not_idempotent,
            )

        @classmethod
        def validate_inputs(cls):
            # Keep native parameter validation. Only the class is needed here.
            if cls.runtime is not None:
                try:
                    software = getattr(cls.storage(), "software", None)
                    if software is not None:
                        software.admit(entry.bundle_id)
                except StorageError as exc:
                    return f"{exc.code}: {entry.bundle_id}"
            return True

        @classmethod
        def execute(cls, **inputs: object) -> io.NodeOutput:
            """Execute using the storage already opened by the host."""
            return execute_with_diagnostics(cls, entry.node_id, lambda: _execute(cls, entry, inputs),
                                            receipt_key=node.receipt_key,
                                            format_failure=extract_failure_for_host if any(
                                                p.members == "selection" for p in node.outputs) else core_failure_for_host)

    return DeclaredNode


def _execute(cls, entry: Registration, inputs: dict[str, object]) -> io.NodeOutput:
    from comfy.model_management import throw_exception_if_processing_interrupted
    from comfy_api.latest import ComfyAPISync

    storage = cls.storage()
    with cls.runtime.lifecycle.storage_request() as active:
        if active is not storage:
            raise StorageError("STORAGE_UNAVAILABLE", f"{entry.node_id}: storage closed before execution")

        def checkpoint() -> None:
            throw_exception_if_processing_interrupted()
            if storage.closing.is_set():
                raise StorageError("OPERATION_CANCELLED", f"{entry.node_id}: storage is closing")

        hidden = getattr(cls, "hidden", None)
        result = execute_node(entry, inputs, storage, node_id=getattr(hidden, "unique_id", None),
                              metadata=getattr(hidden, "extra_pnginfo", None), checkpoint=checkpoint,
                              progress=ComfyAPISync().execution.set_progress)
        return io.NodeOutput(*result.values, ui={**result.ui, "astrophoto_event_attrs": result.attrs})


def _port_type(name: str):
    native = getattr(io, name, None)
    if native is not None:
        return native
    if name.isupper():
        return io.Custom(name)
    raise ValueError(f"Unknown ComfyUI port type {name!r}")


def _wired_input(port: Input, entry: Registration) -> io.Input:
    kind = entry.port_type(port)
    if isinstance(port, MultiInput):
        return io.Autogrow.Input(port.id, template=io.Autogrow.TemplatePrefix(
            _port_type(kind).Input(port.prefix, optional=True, display_name=port.display_name),
            prefix=port.prefix, min=1, max=port.maximum,
        ), display_name=port.display_name)
    options = {"force_input": True} if kind in ("Float", "Int", "String", "Boolean") else {}
    return _port_type(kind).Input(port.id, display_name=port.display_name, tooltip=port.description,
                                  optional=not port.required, **options)


def _parameter_input(param: Parameter, sliders: set[Parameter]) -> io.Input:
    options = {"display_name": param.display_name, "tooltip": param.description}
    custom = {"FileSelection": "ASTRO_SINGLE_FILE", "FileSelections": "ASTRO_FILE_SELECTION",
              "ImportCatalog": "ASTRO_IMPORT_CATALOG"}
    if param.type in custom:
        return io.Custom(custom[param.type]).Input(param.id, **options)
    if param.type in ("Rect", "Points"):
        # Geometry is a single widget value, even when its editor overlays a Preview.
        return io.Custom(f"ASTRO_{param.type.upper()}").Input(param.id, **options, extra_dict={"default": param.default})
    if param.type in ("Int", "Float"):
        # The native float widget otherwise silently defaults to 0..2048 for physical FITS values.
        limit = 3.4028234663852886e38 if param.type == "Float" else 2**53 - 1
        options.update(min=param.min if param.min is not None else -limit,
                       max=param.max if param.max is not None else limit, step=param.step,
                       display_mode=io.NumberDisplay.slider if param in sliders else io.NumberDisplay.number)
    elif param.type == "Combo":
        options["options"] = list(param.options)
    return _port_type(param.type).Input(param.id, default=param.default, **options)
