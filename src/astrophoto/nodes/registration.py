"""Expand software declarations into uniquely named host registrations."""

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal

from .declarations.components import NodeComponentDescriptor
from .declarations.definition import HostNodeDefinition, resolve_node_components
from .declarations.locales import LocalizedTextValue
from .declarations.ports import NodeInputPort, NodeOutputPort
from .processes import IdleSessionProvider

type SoftwareSettingValue = bool | int

# JSON settings must round-trip through the browser without integer rounding.
MAXIMUM_SETTING_INTEGER = 2**53 - 1


@dataclass(frozen=True, kw_only=True)
class SoftwareSettingDefinition:
    """Declare a typed preference rendered in the external program detail page."""

    program_setting_id: str
    setting_title_text: LocalizedTextValue
    setting_description_text: LocalizedTextValue
    default_setting_value: SoftwareSettingValue
    choice_option_values: tuple[int, ...] = ()
    minimum_allowed_value: int | None = None
    maximum_allowed_value: int | None = None
    setting_unit_name: Literal["seconds"] | None = None
    is_advanced_setting: bool = False

    def __post_init__(self) -> None:
        """Reject conflicting controls and unsafe or reserved TOML keys at declaration time."""
        if not re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", self.program_setting_id) or self.program_setting_id in {
            "enabled",
            "path",
            "is_software_enabled",
            "executable_file_path",
        }:
            raise ValueError(f"Invalid software setting identifier: {self.program_setting_id}")
        for localized_setting_text in (self.setting_title_text, self.setting_description_text):
            if not localized_setting_text.english_text_value.strip() or not localized_setting_text.chinese_text_value.strip():
                raise ValueError(f"Missing software setting translation: {self.program_setting_id}")
        numeric_setting_limits = (self.minimum_allowed_value, self.maximum_allowed_value)
        if (
            type(self.default_setting_value) not in (bool, int)
            or self.setting_unit_name not in (None, "seconds")
            or type(self.is_advanced_setting) is not bool
            or any(
                type(option_value_number) is not int or abs(option_value_number) > MAXIMUM_SETTING_INTEGER
                for option_value_number in self.choice_option_values
            )
            or len(set(self.choice_option_values)) != len(self.choice_option_values)
            or any(
                type(bound_value_number) is not int or abs(bound_value_number) > MAXIMUM_SETTING_INTEGER
                for bound_value_number in numeric_setting_limits
                if bound_value_number is not None
            )
            or (self.choice_option_values and numeric_setting_limits != (None, None))
            or (
                type(self.default_setting_value) is bool
                and (self.choice_option_values or self.setting_unit_name or numeric_setting_limits != (None, None))
            )
        ):
            raise ValueError(f"Invalid software setting declaration: {self.program_setting_id}")
        self.validate_setting_value(self.default_setting_value)

    @property
    def setting_control_kind(self) -> Literal["toggle", "select", "integer"]:
        """Select a control from the declared scalar type and choices."""
        if type(self.default_setting_value) is bool:
            return "toggle"
        return "select" if self.choice_option_values else "integer"

    def validate_setting_value(self, supplied_setting_value: object) -> None:
        """Apply the same constraints to defaults, saved values and HTTP edits.

        Args:
            supplied_setting_value: Value before dispatch to an adapter.

        Raises:
            ValueError: Invalid type, choice or range.
        """
        if type(supplied_setting_value) is not type(self.default_setting_value):
            raise ValueError(self.program_setting_id)
        if type(supplied_setting_value) is int and (
            abs(supplied_setting_value) > MAXIMUM_SETTING_INTEGER
            or (self.choice_option_values and supplied_setting_value not in self.choice_option_values)
            or (self.minimum_allowed_value is not None and supplied_setting_value < self.minimum_allowed_value)
            or (self.maximum_allowed_value is not None and supplied_setting_value > self.maximum_allowed_value)
        ):
            raise ValueError(self.program_setting_id)


@dataclass(frozen=True)
class ExternalProgramDefinition:
    """Provide detection, validation and lifecycle hooks for a local program."""

    download_location_url: str
    program_detection_callback: Callable[[], Path | None]
    program_validation_callback: Callable[[Path], tuple[str, str | None]]
    program_creation_callback: Callable[[Path], object]
    program_shutdown_callback: Callable[[], None] | None = None
    idle_session_provider: IdleSessionProvider | None = None
    startup_memory_bytes: int = 0
    validation_memory_bytes: int = 0
    runtime_setting_definitions: tuple[SoftwareSettingDefinition, ...] = ()
    apply_settings_callback: Callable[[Mapping[str, SoftwareSettingValue]], None] | None = None
    product_management_callback: Callable[[Path, str, str | None, Callable[[dict], None]], dict] | None = None
    product_management_kind: Literal["licenses", "plugins", "models"] | None = None
    runtime_signature_callback: Callable[[str], tuple] | None = None

    def __post_init__(self) -> None:
        """Require a single consumer and unique wire keys for configurable programs."""
        if bool(self.runtime_setting_definitions) != (self.apply_settings_callback is not None):
            raise ValueError("Program settings require both declarations and a settings callback")
        if len({program_setting_spec.program_setting_id for program_setting_spec in self.runtime_setting_definitions}) != len(
            self.runtime_setting_definitions
        ):
            raise ValueError("Duplicate software setting identifier")


@dataclass(frozen=True)
class SoftwareBundleDefinition:
    """Group node declarations under one software identity and enablement policy."""

    registered_software_identifier: str
    software_display_name: LocalizedTextValue
    software_description_text: LocalizedTextValue
    declared_node_definitions: tuple[HostNodeDefinition, ...]
    environment_provider_callback: Callable[[], object] = lambda: None
    is_enabled_by_default: bool = True
    external_program_definition: ExternalProgramDefinition | None = None


@dataclass(frozen=True)
class NodeRegistrationRecord:
    """Bind a resolved node variant to the software that provides it."""

    declared_node_definition: HostNodeDefinition
    software_bundle_definition: SoftwareBundleDefinition
    is_batch_variant: bool = False

    @property
    def resolved_component_descriptors(self) -> tuple[NodeComponentDescriptor, ...]:
        """Return validated components for the registered node."""
        return resolve_node_components(self.declared_node_definition)

    @property
    def registered_input_ports(self) -> tuple[NodeInputPort[Any], ...]:
        """Promote only the batch source to a sequence."""
        declared_execution_policy = self.declared_node_definition.batch_execution_policy
        return tuple(
            replace(declared_input_port, port_media_kind="sequence")
            if self.is_batch_variant and declared_execution_policy and declared_input_port is declared_execution_policy.batch_source_input
            else declared_input_port
            for declared_input_port in self.declared_node_definition.declared_input_ports
        )

    @property
    def registered_output_ports(self) -> tuple[NodeOutputPort, ...]:
        """Promote every output to a sequence for batch registrations."""
        return (
            tuple(
                replace(declared_output_port, port_media_kind="sequence")
                for declared_output_port in self.declared_node_definition.declared_output_ports
            )
            if self.is_batch_variant
            else self.declared_node_definition.declared_output_ports
        )


def register_software_bundles(
    *declared_software_bundles: SoftwareBundleDefinition,
) -> tuple[NodeRegistrationRecord, ...]:
    """Expand batch variants and reject duplicate software or node IDs.

    Args:
        declared_software_bundles: Software bundles whose nodes become registrations.
    """
    registration_entries_by_node_id: dict[str, NodeRegistrationRecord] = {}
    if len({declared_software_bundle.registered_software_identifier for declared_software_bundle in declared_software_bundles}) != len(
        declared_software_bundles
    ):
        raise ValueError("Duplicate software ID")
    for declared_software_bundle in declared_software_bundles:
        for declared_node_definition in declared_software_bundle.declared_node_definitions:
            for is_batch_variant in (False, True) if declared_node_definition.batch_execution_policy else (False,):
                resolved_node_definition = (
                    replace(
                        declared_node_definition,
                        node_type_identifier=declared_node_definition.node_type_identifier + "Batch",
                        display_title_text=LocalizedTextValue(
                            "Batch " + declared_node_definition.display_title_text.english_text_value,
                            "批量" + declared_node_definition.display_title_text.chinese_text_value,
                        ),
                    )
                    if is_batch_variant
                    else declared_node_definition
                )
                if resolved_node_definition.node_type_identifier in registration_entries_by_node_id:
                    raise ValueError(resolved_node_definition.node_type_identifier)
                registration_entries_by_node_id[resolved_node_definition.node_type_identifier] = NodeRegistrationRecord(
                    resolved_node_definition,
                    declared_software_bundle,
                    is_batch_variant,
                )
    return tuple(registration_entries_by_node_id.values())
