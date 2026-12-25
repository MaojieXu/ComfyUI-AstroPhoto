"""Adapt a bundle to native ComfyUI V3 nodes."""

from __future__ import annotations

import json
from typing import Any, cast

from comfy_api.latest import io

from ...app import AstroPhotoApplication
from ...nodes import Input, Parameter, Registration
from ...services import LibraryServiceRegistry
from ...services.nodes.execution import run_node_operation
from ...services.nodes.resources import run_resource_operation
from .identifiers import convert_execution_to_cache_node_identifier
from .views import RESOURCE_CONTROL_KINDS, build_execution_receipt, build_view_schema


def _build_parameter_widget(declared_node_parameter: Parameter[Any], parameter_control_kind: str) -> io.Input:
    """Build the native ComfyUI widget for one classified parameter.

    Args:
        declared_node_parameter: Parameter declaration supplying labels and constraints.
        parameter_control_kind: Shared control kind produced by the view classifier.

    Returns:
        Native ComfyUI input widget descriptor for the parameter.
    """
    parameter_widget_options: dict[str, Any] = {
        "display_name": declared_node_parameter.label.en,
        "default": declared_node_parameter.default,
        "socketless": True,
    }
    if declared_node_parameter.summary or declared_node_parameter.description:
        parameter_widget_options["tooltip"] = (declared_node_parameter.summary or declared_node_parameter.description).en
    if parameter_control_kind in ("rect", "points", "regions"):
        parameter_widget_options["default"] = json.dumps(declared_node_parameter.default, separators=(",", ":"))
        return io.String.Input(declared_node_parameter.id, **parameter_widget_options)
    if parameter_control_kind in RESOURCE_CONTROL_KINDS:
        return io.String.Input(declared_node_parameter.id, **parameter_widget_options)
    if parameter_control_kind == "select":
        return io.Combo.Input(
            declared_node_parameter.id,
            options=list(declared_node_parameter.options),
            **parameter_widget_options,
        )
    if parameter_control_kind == "toggle":
        return io.Boolean.Input(declared_node_parameter.id, **parameter_widget_options)
    if parameter_control_kind == "slider":
        parameter_widget_options["display_mode"] = io.NumberDisplay.slider
    numeric_input_class = io.Int if isinstance(declared_node_parameter.default, int) else io.Float
    parameter_widget_options.update(
        min=declared_node_parameter.min,
        max=declared_node_parameter.max,
        step=declared_node_parameter.step,
    )
    return numeric_input_class.Input(declared_node_parameter.id, **parameter_widget_options)


def _build_input_port(declared_node_input: Input[Any], is_legacy_port_enabled: bool) -> io.Input:
    """Build the native ComfyUI input port accepting legacy and modern file types.

    Args:
        declared_node_input: Declared image or sequence input port.
        is_legacy_port_enabled: Whether resource nodes prefer legacy host types first.

    Returns:
        Native ComfyUI input descriptor accepting both host interface variants.
    """
    is_image_input_port = declared_node_input.kind == "image"
    legacy_input_port_type = io.Custom("IMAGE_PATH" if is_image_input_port else "FOLDER_PATH")
    modern_input_port_type = io.Custom("ASTROPHOTO_IMAGE" if is_image_input_port else "ASTROPHOTO_SEQUENCE")
    port_type_options = (
        (legacy_input_port_type, modern_input_port_type) if is_legacy_port_enabled else (modern_input_port_type, legacy_input_port_type)
    )
    if declared_node_input.prefix:
        prefix_port_template = io.MultiType.Input(
            declared_node_input.prefix,
            list(port_type_options),
            optional=True,
            display_name=declared_node_input.label.en,
        )
        return io.Autogrow.Input(
            declared_node_input.id,
            io.Autogrow.TemplatePrefix(prefix_port_template, prefix=declared_node_input.prefix, max=100),
            display_name=declared_node_input.label.en,
        )
    return io.MultiType.Input(
        declared_node_input.id,
        list(port_type_options),
        display_name=declared_node_input.label.en,
        optional=declared_node_input.optional,
    )


def build_host_node_adapter(
    bound_application_instance: AstroPhotoApplication[object],
    node_registration_entry: Registration,
) -> type[io.ComfyNode]:
    """Adapt one registered node declaration to a native ComfyUI V3 node class.

    Args:
        bound_application_instance: Application supplying software and storage services.
        node_registration_entry: Registered node declaration and component bindings.

    Returns:
        Native ComfyUI node class bound to the application.
    """
    declared_node_definition = node_registration_entry.node
    registered_output_ports = node_registration_entry.outputs
    component_layout_schema = build_view_schema(node_registration_entry)
    is_resource_node = declared_node_definition.resource is not None
    is_native_image_node = declared_node_definition.resource == "matrix" or declared_node_definition.image_backend is not None

    # ComfyUI skips native widget checks for every argument accepted by **kwargs.
    def is_software_execution_available(node_class_type: type[io.ComfyNode], astrophoto_canvas_id: int = 0) -> bool | str:
        """Check whether software is enabled for one native node execution.

        Args:
            node_class_type: Native ComfyUI node class performing the validation.
            astrophoto_canvas_id: Canvas identifier supplied by the host widget.

        Returns:
            True when enabled, or a user-facing disabled reason.
        """
        return (
            bound_application_instance.software_registry_service.is_software_enabled(
                node_registration_entry.bundle
            )
            or f"Software disabled or unavailable: {node_registration_entry.bundle.id}. Check Settings > Software."
        )

    class DeclaredHostNode(io.ComfyNode):
        """Native ComfyUI node adapter for one AstroPhoto declaration."""

        @classmethod
        def define_schema(cls) -> io.Schema:
            """Declare the native ComfyUI schema for the registered node."""
            component_schema_metadata = {
                **component_layout_schema,
                "managedSoftware": node_registration_entry.bundle.id
                in bound_application_instance.software_registry_service.software_items_by_id,
            }
            schema_input_descriptors = [
                io.Image.Input(declared_node_input.id, display_name=declared_node_input.label.en)
                if is_native_image_node
                else _build_input_port(declared_node_input, is_resource_node)
                for declared_node_input in node_registration_entry.inputs
            ]
            schema_input_descriptors.extend(
                _build_parameter_widget(declared_node_parameter, control_schema_spec["kind"])
                for declared_node_parameter, control_schema_spec in zip(
                    declared_node_definition.parameters,
                    component_layout_schema["controls"],
                    strict=True,
                )
            )
            schema_input_descriptors.extend(
                [
                    io.Int.Input("astrophoto_canvas_id", default=0, socketless=True),
                    io.Boolean.Input(
                        "astrophoto_preview",
                        default=False,
                        optional=True,
                        socketless=True,
                        extra_dict={"astrophoto_components": component_schema_metadata},
                    ),
                ]
            )
            if node_registration_entry.batch:
                schema_input_descriptors.append(io.Int.Input("astrophoto_frame", default=-1, min=-1, optional=True, socketless=True))
            if not is_resource_node:
                schema_input_descriptors.append(io.Boolean.Input("astrophoto_readonly", default=False, optional=True, socketless=True))
            return io.Schema(
                node_id=declared_node_definition.node_id,
                has_intermediate_output=True,
                is_output_node=declared_node_definition.terminal,
                display_name=declared_node_definition.title.en,
                category="/".join(
                    ["AstroPhoto", node_registration_entry.bundle.name.en]
                    + ([declared_node_definition.category.en] if declared_node_definition.category else [])
                ),
                description=declared_node_definition.description.en,
                inputs=schema_input_descriptors,
                hidden=[io.Hidden.unique_id, io.Hidden.prompt] if is_native_image_node else [io.Hidden.unique_id],
                search_aliases=[declared_node_definition.title.zh],
                outputs=[
                    io.Image.Output(id=declared_output_port.id, display_name=declared_output_port.label.en)
                    if is_native_image_node
                    else io.Custom(
                        ("FOLDER_PATH" if declared_output_port.kind == "folder" else "IMAGE_PATH")
                        if is_resource_node
                        else "ASTROPHOTO_" + declared_output_port.kind.upper()
                    ).Output(
                        id=declared_output_port.id,
                        display_name=declared_output_port.label.en,
                    )
                    for declared_output_port in registered_output_ports
                ],
            )

        @classmethod
        def validate_inputs(cls, astrophoto_canvas_id: int = 0) -> bool | str:
            """Check whether the registered software is enabled for this node.

            Args:
                astrophoto_canvas_id: Canvas identifier supplied by the host widget.

            Returns:
                True when enabled, or a user-facing disabled reason.
            """
            return is_software_execution_available(cls, astrophoto_canvas_id)

        @classmethod
        def fingerprint_inputs(cls, **kwargs: Any) -> int | str | None:
            """Compute the host input fingerprint for one node execution.

            Args:
                kwargs: Native host arguments supplied for the node execution.

            Returns:
                Stable host input fingerprint or prompt identifier.
            """
            if declared_node_definition.resource in ("file", "folder", "collect_image", "collect_folder"):
                from comfy_execution.utils import current_prompt_id

                return current_prompt_id.get()
            cache_input_parameters = tuple(
                kwargs.get(declared_node_parameter.id, declared_node_parameter.default)
                for declared_node_parameter in declared_node_definition.parameters
            )
            if declared_node_definition.resource == "matrix":
                from .image import resolve_source_signature

                with bound_application_instance.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                    cache_input_parameters += resolve_source_signature(
                        cast(
                            LibraryServiceRegistry,
                            library_service_binding.active_library_services,
                        ).library_media_runtime,
                        kwargs["source"],
                    )
            if node_registration_entry.bundle.external:
                cache_input_parameters += (
                    bound_application_instance.software_registry_service.get_software_program(
                        node_registration_entry.bundle
                    ),
                )
            if kwargs.get("astrophoto_readonly"):
                cache_input_parameters += ("readonly",)
            if kwargs.get("astrophoto_preview") and node_registration_entry.batch:
                cache_input_parameters += (kwargs.get("astrophoto_frame", -1),)
            execution_node_identifier = cls.hidden.unique_id
            cache_node_identifier = convert_execution_to_cache_node_identifier(execution_node_identifier)
            return bound_application_instance.canvas_result_cache.node_result_store.calculate_input_fingerprint(
                kwargs["astrophoto_canvas_id"],
                cache_node_identifier,
                "preview" if kwargs.get("astrophoto_preview") else "output",
                cache_input_parameters,
                registered_node_type=declared_node_definition.node_id,
            )

        @classmethod
        def execute(cls, **kwargs: Any) -> io.NodeOutput:
            """Execute one native node operation through the AstroPhoto host boundary.

            Args:
                kwargs: Native host arguments supplied for the node execution.

            Returns:
                Native node outputs and compact AstroPhoto UI payloads.
            """
            from comfy.model_management import throw_exception_if_processing_interrupted

            if not bound_application_instance.software_registry_service.is_software_enabled(
                node_registration_entry.bundle
            ):
                raise RuntimeError(f"Software disabled or unavailable: {node_registration_entry.bundle.id}. Check Settings > Software.")
            execution_node_identifier = cls.hidden.unique_id
            cache_node_identifier = convert_execution_to_cache_node_identifier(execution_node_identifier)
            target_canvas_identifier = kwargs["astrophoto_canvas_id"]
            is_preview_execution = kwargs.get("astrophoto_preview", False)
            with bound_application_instance.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                active_library_services = cast(LibraryServiceRegistry, library_service_binding.active_library_services)
                media_library_runtime = active_library_services.library_media_runtime
                node_result_store = active_library_services.canvas_result_cache.node_result_store
                if is_native_image_node:
                    from .image import run_native_image_operation

                    return run_native_image_operation(
                        bound_application_instance,
                        active_library_services,
                        node_registration_entry,
                        target_canvas_identifier,
                        execution_node_identifier,
                        cache_node_identifier,
                        is_preview_execution,
                        kwargs,
                        cls.hidden.prompt,
                        throw_exception_if_processing_interrupted,
                    )
                if is_resource_node:
                    from comfy_execution.utils import current_prompt_id

                    if not bound_application_instance.application_runtime_context.is_trusted_local_host:
                        raise RuntimeError("Resource nodes require the local workbench")
                    node_operation_result = run_resource_operation(
                        node_registration_entry,
                        node_result_store,
                        media_library_runtime,
                        target_canvas_identifier,
                        cache_node_identifier,
                        kwargs,
                        is_preview_execution,
                        throw_exception_if_processing_interrupted,
                        current_prompt_id.get(),
                    )
                    if isinstance(node_operation_result, int):
                        return io.NodeOutput(
                            ui={
                                "astrophoto_import_task": [
                                    {
                                        "id": node_operation_result,
                                        "canvas_id": target_canvas_identifier,
                                        "node_id": cache_node_identifier,
                                    }
                                ]
                            }
                        )
                else:
                    node_operation_result = run_node_operation(
                        node_registration_entry,
                        node_result_store,
                        target_canvas_identifier,
                        cache_node_identifier,
                        kwargs,
                        is_preview_execution,
                        throw_exception_if_processing_interrupted,
                        media_library_runtime,
                        is_readonly_execution=bool(is_preview_execution and kwargs.get("astrophoto_readonly")),
                        configured_external_program=bound_application_instance.software_registry_service.get_software_program(node_registration_entry.bundle)
                        if node_registration_entry.bundle.external
                        else None,
                    )
                execution_receipt_payload = build_execution_receipt(
                    node_registration_entry,
                    node_result_store,
                    node_operation_result,
                    kwargs,
                    execution_node_identifier=execution_node_identifier,
                )
            return io.NodeOutput(
                *(node_operation_result.resolve_output_port(declared_output_port) for declared_output_port in registered_output_ports),
                ui={"astrophoto_result": [execution_receipt_payload]},
            )

    DeclaredHostNode.__name__ = declared_node_definition.node_id
    return DeclaredHostNode
