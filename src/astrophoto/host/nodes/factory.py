"""Adapt a bundle to native ComfyUI V3 nodes."""

from __future__ import annotations

import json
from typing import Any, cast

from comfy_api.latest import io

from ...app import AstroPhotoApplication
from ...nodes import NodeInputPort, NodeParameterDescriptor, NodeRegistrationRecord
from ...nodes.processes import bind_process_feedback
from ...services import LibraryServiceRegistry
from ...services.nodes.execution import ALL_BATCH_FRAMES, run_node_operation
from ...services.nodes.resources import run_resource_operation
from .identifiers import convert_execution_to_cache_node_identifier
from .views import RESOURCE_CONTROL_KINDS, build_execution_receipt, build_view_schema


def _build_parameter_widget(declared_node_parameter: NodeParameterDescriptor[Any], parameter_control_kind: str) -> io.Input:
    """Build the native ComfyUI widget for one classified parameter.

    Args:
        declared_node_parameter: Parameter declaration supplying labels and constraints.
        parameter_control_kind: Shared control kind produced by the view classifier.

    Returns:
        Native ComfyUI input widget descriptor for the parameter.
    """
    parameter_widget_options: dict[str, Any] = {
        "display_name": declared_node_parameter.parameter_display_label.english_text_value,
        "default": declared_node_parameter.default_parameter_value,
        "socketless": True,
    }
    parameter_tooltip_text = declared_node_parameter.parameter_summary_text or declared_node_parameter.parameter_description_text
    if parameter_tooltip_text:
        parameter_widget_options["tooltip"] = parameter_tooltip_text.english_text_value
    if parameter_control_kind in ("rect", "points", "regions"):
        parameter_widget_options["default"] = json.dumps(
            declared_node_parameter.default_parameter_value,
            separators=(",", ":"),
        )
        return io.String.Input(declared_node_parameter.declared_parameter_identifier, **parameter_widget_options)
    if parameter_control_kind in RESOURCE_CONTROL_KINDS:
        return io.String.Input(declared_node_parameter.declared_parameter_identifier, **parameter_widget_options)
    if parameter_control_kind == "select":
        return io.Combo.Input(
            declared_node_parameter.declared_parameter_identifier,
            options=list(declared_node_parameter.choice_option_values),
            **parameter_widget_options,
        )
    if parameter_control_kind == "toggle":
        return io.Boolean.Input(declared_node_parameter.declared_parameter_identifier, **parameter_widget_options)
    if parameter_control_kind == "slider":
        parameter_widget_options["display_mode"] = io.NumberDisplay.slider
    numeric_input_class = io.Int if isinstance(declared_node_parameter.default_parameter_value, int) else io.Float
    parameter_widget_options.update(
        min=declared_node_parameter.minimum_allowed_value,
        max=declared_node_parameter.maximum_allowed_value,
        step=declared_node_parameter.parameter_step_increment,
    )
    return numeric_input_class.Input(
        declared_node_parameter.declared_parameter_identifier,
        **parameter_widget_options,
    )


def _build_input_port(declared_node_input: NodeInputPort[Any], is_legacy_port_enabled: bool, is_sequence_allowed: bool) -> io.Input:
    """Build the native ComfyUI input port accepting legacy and modern file types.

    Args:
        declared_node_input: Declared image or sequence input port.
        is_legacy_port_enabled: Whether resource nodes prefer legacy host types first.
        is_sequence_allowed: Allow either an image or a sequence at the library sink.

    Returns:
        Native ComfyUI input descriptor accepting both host interface variants.
    """
    is_image_input_port = declared_node_input.port_media_kind in ("image", "image_or_sequence")
    legacy_input_port_type = io.Custom("IMAGE_PATH" if is_image_input_port else "FOLDER_PATH")
    modern_input_port_type = io.Custom("ASTROPHOTO_IMAGE" if is_image_input_port else "ASTROPHOTO_SEQUENCE")
    port_type_options = (
        (legacy_input_port_type, modern_input_port_type) if is_legacy_port_enabled else (modern_input_port_type, legacy_input_port_type)
    )
    if is_sequence_allowed:
        port_type_options = (*port_type_options, io.Custom("FOLDER_PATH"), io.Custom("ASTROPHOTO_SEQUENCE"))
    if declared_node_input.dynamic_port_prefix:
        prefix_port_template = io.MultiType.Input(
            declared_node_input.dynamic_port_prefix,
            list(port_type_options),
            optional=True,
            display_name=declared_node_input.port_display_label.english_text_value,
        )
        return io.Autogrow.Input(
            declared_node_input.node_port_identifier,
            io.Autogrow.TemplatePrefix(
                prefix_port_template,
                prefix=declared_node_input.dynamic_port_prefix,
                max=100,
            ),
            display_name=declared_node_input.port_display_label.english_text_value,
        )
    return io.MultiType.Input(
        declared_node_input.node_port_identifier,
        list(port_type_options),
        display_name=declared_node_input.port_display_label.english_text_value,
        optional=declared_node_input.is_port_optional,
        tooltip=declared_node_input.port_description_text.english_text_value if declared_node_input.port_description_text else None,
    )


def build_host_node_adapter(
    bound_application_instance: AstroPhotoApplication[object],
    node_registration_entry: NodeRegistrationRecord,
) -> type[io.ComfyNode]:
    """Adapt one registered node declaration to a native ComfyUI V3 node class.

    Args:
        bound_application_instance: Application supplying software and storage services.
        node_registration_entry: Registered node declaration and component bindings.

    Returns:
        Native ComfyUI node class bound to the application.
    """
    declared_node_definition = node_registration_entry.declared_node_definition
    registered_output_ports = node_registration_entry.registered_output_ports
    component_layout_schema = build_view_schema(node_registration_entry)
    is_resource_node = declared_node_definition.resource_action_kind is not None
    is_native_image_node = (
        declared_node_definition.resource_action_kind == "matrix"
        or any(output_port_record.port_media_kind == "native_image" for output_port_record in registered_output_ports)
        or declared_node_definition.image_backend_callback is not None
    )

    def get_software_block_reason() -> str | None:
        """Recheck mutable software settings and executable identity on every call."""
        registered_software_bundle = node_registration_entry.software_bundle_definition
        if registered_software_bundle.registered_software_identifier == "core":
            return None
        if bound_application_instance.software_registry_service.is_software_enabled(registered_software_bundle):
            return None
        return f"Software disabled or unavailable: {registered_software_bundle.registered_software_identifier}. Check Settings > Software."

    class DeclaredHostNode(io.ComfyNode):
        """Native ComfyUI node adapter for one AstroPhoto declaration."""

        @classmethod
        def define_schema(cls) -> io.Schema:
            """Declare the native ComfyUI schema for the registered node."""
            component_schema_metadata = {
                **component_layout_schema,
                "managedSoftware": node_registration_entry.software_bundle_definition.registered_software_identifier
                in bound_application_instance.software_registry_service.software_items_by_id,
            }
            schema_input_descriptors = [
                io.Image.Input(
                    declared_node_input.node_port_identifier,
                    display_name=declared_node_input.port_display_label.english_text_value,
                )
                if declared_node_definition.image_backend_callback is not None
                or declared_node_input.port_media_kind == "native_image"
                else _build_input_port(
                    declared_node_input,
                    is_resource_node or declared_node_definition.is_frame_adapter_enabled,
                    declared_node_input.port_media_kind == "image_or_sequence",
                )
                for declared_node_input in node_registration_entry.registered_input_ports
            ]
            schema_input_descriptors.extend(
                _build_parameter_widget(declared_node_parameter, control_schema_spec["kind"])
                for declared_node_parameter, control_schema_spec in zip(
                    declared_node_definition.declared_parameter_descriptors,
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
            if node_registration_entry.is_batch_variant:
                schema_input_descriptors.append(
                    io.Int.Input("astrophoto_frame", default=ALL_BATCH_FRAMES, min=ALL_BATCH_FRAMES, optional=True, socketless=True)
                )
            if not is_resource_node:
                schema_input_descriptors.append(io.Boolean.Input("astrophoto_readonly", default=False, optional=True, socketless=True))
            return io.Schema(
                node_id=declared_node_definition.node_type_identifier,
                has_intermediate_output=True,
                is_output_node=declared_node_definition.is_terminal_node,
                display_name=declared_node_definition.display_title_text.english_text_value,
                category="/".join(
                    ["AstroPhoto", node_registration_entry.software_bundle_definition.software_display_name.english_text_value]
                    + (
                        [declared_node_definition.category_label_text.english_text_value]
                        if declared_node_definition.category_label_text
                        else []
                    )
                ),
                description=declared_node_definition.display_description_text.english_text_value,
                inputs=schema_input_descriptors,
                hidden=[io.Hidden.unique_id, io.Hidden.prompt] if is_native_image_node else [io.Hidden.unique_id],
                search_aliases=[
                    declared_node_definition.display_title_text.chinese_text_value,
                    *declared_node_definition.node_search_aliases,
                ],
                outputs=[
                    io.Image.Output(
                        id=declared_output_port.node_port_identifier,
                        display_name=declared_output_port.port_display_label.english_text_value,
                    )
                    if is_native_image_node
                    else io.Custom(
                        ("FOLDER_PATH" if declared_output_port.port_media_kind in ("folder", "sequence") else "IMAGE_PATH")
                        if is_resource_node or declared_node_definition.is_frame_adapter_enabled
                        else "ASTROPHOTO_" + declared_output_port.port_media_kind.upper()
                    ).Output(
                        id=declared_output_port.node_port_identifier,
                        display_name=declared_output_port.port_display_label.english_text_value,
                    )
                    for declared_output_port in registered_output_ports
                ],
            )

        # ComfyUI skips native widget checks for every argument accepted by **kwargs.
        @classmethod
        def validate_inputs(cls, astrophoto_canvas_id: int = 0) -> bool | str:
            """Check whether the registered software is enabled for this node.

            Args:
                astrophoto_canvas_id: Canvas identifier supplied by the host widget.

            Returns:
                True when enabled, or a user-facing disabled reason.
            """
            return get_software_block_reason() or True

        @classmethod
        def fingerprint_inputs(cls, **node_input_values: Any) -> int | str | None:
            """Compute the host input fingerprint for one node execution.

            Args:
                node_input_values: Native host arguments supplied for the node execution.

            Returns:
                Stable host input fingerprint or prompt identifier.
            """
            if declared_node_definition.resource_action_kind in (
                "file",
                "folder",
                "collect",
                "from_image",
            ):
                from comfy_execution.utils import current_prompt_id

                return current_prompt_id.get()
            cache_input_parameters = tuple(
                node_input_values.get(
                    declared_node_parameter.declared_parameter_identifier,
                    declared_node_parameter.default_parameter_value,
                )
                for declared_node_parameter in declared_node_definition.declared_parameter_descriptors
            )
            if declared_node_definition.resource_action_kind == "matrix":
                from .image import resolve_source_signature

                with bound_application_instance.library_storage_manager.acquire_library_service_binding() as library_service_binding:
                    cache_input_parameters += resolve_source_signature(
                        cast(
                            LibraryServiceRegistry,
                            library_service_binding.active_library_services,
                        ).library_media_runtime,
                        node_input_values["source"],
                    )
            external_program_definition = node_registration_entry.software_bundle_definition.external_program_definition
            if external_program_definition:
                if external_program_definition.runtime_signature_callback:
                    cache_input_parameters += external_program_definition.runtime_signature_callback(
                        declared_node_definition.node_type_identifier
                    )
                cache_input_parameters += (
                    bound_application_instance.software_registry_service.get_software_program(
                        node_registration_entry.software_bundle_definition
                    ),
                )
            if node_input_values.get("astrophoto_readonly"):
                cache_input_parameters += ("readonly",)
            if node_input_values.get("astrophoto_preview") and node_registration_entry.is_batch_variant:
                cache_input_parameters += (node_input_values.get("astrophoto_frame", ALL_BATCH_FRAMES),)
            execution_node_identifier = cls.hidden.unique_id
            cache_node_identifier = convert_execution_to_cache_node_identifier(execution_node_identifier)
            return bound_application_instance.canvas_result_cache.node_result_store.calculate_input_fingerprint(
                node_input_values["astrophoto_canvas_id"],
                cache_node_identifier,
                "preview" if node_input_values.get("astrophoto_preview") else "output",
                cache_input_parameters,
                registered_node_type=declared_node_definition.node_type_identifier,
            )

        @classmethod
        def execute(cls, **node_input_values: Any) -> io.NodeOutput:
            """Execute one native node operation through the AstroPhoto host boundary.

            Args:
                node_input_values: Native host arguments supplied for the node execution.

            Returns:
                Native node outputs and compact AstroPhoto UI payloads.
            """
            from comfy.model_management import throw_exception_if_processing_interrupted

            if software_block_reason := get_software_block_reason():
                raise RuntimeError(software_block_reason)
            execution_node_identifier = cls.hidden.unique_id
            cache_node_identifier = convert_execution_to_cache_node_identifier(execution_node_identifier)
            target_canvas_identifier = node_input_values["astrophoto_canvas_id"]
            is_preview_execution = node_input_values.get("astrophoto_preview", False)
            process_warning_messages: list[str] = []
            host_progress_indicator = None

            def report_node_progress(process_event_record: dict) -> None:
                """Relay real percentages and retain a bounded set of vendor warnings.

                Args:
                    process_event_record: One adapter event from this execution.
                """
                nonlocal host_progress_indicator
                if process_event_record.get("event") == "warning":
                    warning_message_text = str(process_event_record.get("message", ""))[:512]
                    if warning_message_text and warning_message_text not in process_warning_messages and len(process_warning_messages) < 5:
                        process_warning_messages.append(warning_message_text)
                    return
                progress_percent_value = process_event_record.get("done")
                if type(progress_percent_value) in (float, int) and 0 <= progress_percent_value <= 100:
                    if host_progress_indicator is None:
                        from comfy.utils import ProgressBar

                        host_progress_indicator = ProgressBar(100)
                    host_progress_indicator.update_absolute(int(progress_percent_value))

            with bind_process_feedback(report_node_progress), bound_application_instance.library_storage_manager.acquire_library_service_binding() as library_service_binding:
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
                        node_input_values,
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
                        node_input_values,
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
                        node_input_values,
                        is_preview_execution,
                        throw_exception_if_processing_interrupted,
                        media_library_runtime,
                        is_readonly_execution=bool(is_preview_execution and node_input_values.get("astrophoto_readonly")),
                        configured_external_program=bound_application_instance.software_registry_service.get_software_program(
                            node_registration_entry.software_bundle_definition
                        )
                        if node_registration_entry.software_bundle_definition.external_program_definition
                        else None,
                    )
                execution_receipt_payload = build_execution_receipt(
                    node_registration_entry,
                    node_result_store,
                    node_operation_result,
                    node_input_values,
                    execution_node_identifier=execution_node_identifier,
                )
            if process_warning_messages:
                execution_receipt_payload["warnings"] = process_warning_messages
            return io.NodeOutput(
                *(node_operation_result.resolve_output_port(declared_output_port) for declared_output_port in registered_output_ports),
                ui={"astrophoto_result": [execution_receipt_payload]},
            )

    DeclaredHostNode.__name__ = declared_node_definition.node_type_identifier
    return DeclaredHostNode
