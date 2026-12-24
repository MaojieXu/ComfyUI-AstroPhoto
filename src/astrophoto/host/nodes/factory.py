"""Adapt a bundle to native ComfyUI V3 nodes."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, cast

from comfy_api.latest import io

from ...app import Application
from ...nodes import Input, Parameter, Registration
from ...services import LibraryServiceRegistry
from ...services.nodes.execution import run_node_operation
from ...services.nodes.resources import run_resource_operation
from .views import receipt, view_schema


def _widget(field: Parameter[Any], kind: str) -> io.Input:
    options: dict[str, Any] = {"display_name": field.label.en, "default": field.default, "socketless": True}
    if field.description:
        options["tooltip"] = field.description.en
    if field.geometry:
        options["default"] = json.dumps(field.default, separators=(",", ":"))
        return io.String.Input(field.id, **options)
    if field.resource:
        return io.String.Input(field.id, **options)
    if field.options:
        return io.Combo.Input(field.id, options=list(field.options), **options)
    if isinstance(field.default, bool):
        return io.Boolean.Input(field.id, **options)
    if kind == "slider":
        options["display_mode"] = io.NumberDisplay.slider
    numeric = io.Int if isinstance(field.default, int) else io.Float
    options.update(min=field.min, max=field.max, step=field.step)
    return numeric.Input(field.id, **options)


def _input(field: Input[Any], legacy: bool) -> io.Input:
    image = field.kind == "image"
    old = io.Custom("IMAGE_PATH" if image else "FOLDER_PATH")
    modern = io.Custom("ASTROPHOTO_IMAGE" if image else "ASTROPHOTO_SEQUENCE")
    types = (old, modern) if legacy else (modern, old)
    if field.prefix:
        template = io.MultiType.Input(field.prefix, list(types), optional=True, display_name=field.label.en)
        return io.Autogrow.Input(field.id, io.Autogrow.TemplatePrefix(template, prefix=field.prefix, max=100), display_name=field.label.en)
    return io.MultiType.Input(field.id, list(types), display_name=field.label.en, optional=field.optional)


def build_node(app: Application[object], entry: Registration) -> type[io.ComfyNode]:
    definition = entry.node
    ports = entry.outputs
    layout = view_schema(entry)
    resource = definition.resource is not None
    native = definition.resource == "matrix" or definition.image_backend is not None

    # ComfyUI skips native widget checks for every argument accepted by **kwargs.
    def validate_software(cls: type[io.ComfyNode], astrophoto_canvas_id: int = 0) -> bool | str:
        return (
            app.software.is_software_enabled(entry.bundle)
            or f"Software disabled or unavailable: {entry.bundle.id}. Check Settings > Software."
        )

    class DeclaredNode(io.ComfyNode):
        @classmethod
        def define_schema(cls) -> io.Schema:
            components = {**layout, "managedSoftware": entry.bundle.id in app.software.software_items_by_id}
            inputs = [io.Image.Input(p.id, display_name=p.label.en) if native else _input(p, resource) for p in entry.inputs]
            inputs.extend(_widget(p, spec["kind"]) for p, spec in zip(definition.parameters, layout["controls"], strict=True))
            inputs.extend(
                [
                    io.Int.Input("astrophoto_canvas_id", default=0, socketless=True),
                    io.Boolean.Input(
                        "astrophoto_preview",
                        default=False,
                        optional=True,
                        socketless=True,
                        extra_dict={"astrophoto_components": components},
                    ),
                ]
            )
            if entry.batch:
                inputs.append(io.Int.Input("astrophoto_frame", default=-1, min=-1, optional=True, socketless=True))
            if not resource:
                inputs.append(io.Boolean.Input("astrophoto_readonly", default=False, optional=True, socketless=True))
            return io.Schema(
                node_id=definition.node_id,
                has_intermediate_output=True,
                is_output_node=definition.terminal,
                display_name=definition.title.en,
                category="/".join(["AstroPhoto", entry.bundle.name.en] + ([definition.category.en] if definition.category else [])),
                description=definition.description.en,
                inputs=inputs,
                hidden=[io.Hidden.unique_id, io.Hidden.prompt] if native else [io.Hidden.unique_id],
                search_aliases=[definition.title.zh],
                outputs=[
                    io.Image.Output(id=p.id, display_name=p.label.en)
                    if native
                    else io.Custom(
                        ("FOLDER_PATH" if p.kind == "folder" else "IMAGE_PATH") if resource else "ASTROPHOTO_" + p.kind.upper()
                    ).Output(id=p.id, display_name=p.label.en)
                    for p in ports
                ],
            )

        validate_inputs = classmethod(cast(Callable[..., bool | str], validate_software))

        @classmethod
        def fingerprint_inputs(cls, **kwargs: Any) -> int | str | None:
            if definition.resource in ("file", "folder", "collect_image", "collect_folder"):
                from comfy_execution.utils import current_prompt_id

                return current_prompt_id.get()
            params = tuple(kwargs.get(p.id, p.default) for p in definition.parameters)
            if definition.resource == "matrix":
                from .image import source_signature

                with app.storage.acquire_library_service_binding() as binding:
                    params += source_signature(
                        cast(LibraryServiceRegistry, binding.active_library_services).library_media_runtime,
                        kwargs["source"],
                    )
            if entry.bundle.external:
                params += (app.software.get_software_program(entry.bundle),)
            if kwargs.get("astrophoto_readonly"):
                params += ("readonly",)
            if kwargs.get("astrophoto_preview") and entry.batch:
                params += (kwargs.get("astrophoto_frame", -1),)
            return app.node_cache.node_result_store.calculate_input_fingerprint(
                kwargs["astrophoto_canvas_id"],
                cls.hidden.unique_id.replace(":", "."),
                "preview" if kwargs.get("astrophoto_preview") else "output",
                params,
                registered_node_type=definition.node_id,
            )

        @classmethod
        def execute(cls, **kwargs: Any) -> io.NodeOutput:
            from comfy.model_management import throw_exception_if_processing_interrupted

            if not app.software.is_software_enabled(entry.bundle):
                raise RuntimeError(f"Software disabled or unavailable: {entry.bundle.id}. Check Settings > Software.")
            with app.storage.acquire_library_service_binding() as binding:
                services = cast(LibraryServiceRegistry, binding.active_library_services)
                media = services.library_media_runtime
                results = services.canvas_result_cache.node_result_store
                canvas, node = kwargs["astrophoto_canvas_id"], cls.hidden.unique_id.replace(":", ".")
                trial = kwargs.get("astrophoto_preview", False)
                if native:
                    from .image import execute_image

                    return execute_image(
                        app, services, entry, canvas, node, trial, kwargs, cls.hidden.prompt, throw_exception_if_processing_interrupted
                    )
                if resource:
                    from comfy_execution.utils import current_prompt_id

                    if not app.runtime.trusted_local:
                        raise RuntimeError("Resource nodes require the local workbench")
                    result = run_resource_operation(
                        entry,
                        results,
                        media,
                        canvas,
                        node,
                        kwargs,
                        trial,
                        throw_exception_if_processing_interrupted,
                        current_prompt_id.get(),
                    )
                    if isinstance(result, int):
                        return io.NodeOutput(ui={"astrophoto_import_task": [{"id": result, "canvas_id": canvas, "node_id": node}]})
                else:
                    result = run_node_operation(
                        entry,
                        results,
                        canvas,
                        node,
                        kwargs,
                        trial,
                        throw_exception_if_processing_interrupted,
                        media,
                        is_readonly_execution=bool(trial and kwargs.get("astrophoto_readonly")),
                        configured_external_program=app.software.get_software_program(entry.bundle) if entry.bundle.external else None,
                    )
                data = receipt(entry, results, result, kwargs)
            return io.NodeOutput(*(result.resolve_output_port(port) for port in ports), ui={"astrophoto_result": [data]})

    DeclaredNode.__name__ = definition.node_id
    return DeclaredNode
