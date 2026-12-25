"""Declare typed node controls and validate their ranges and defaults."""

from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any, Literal, cast

from .locales import LocalizedTextValue
from .ports import NodeInputPort

type NodeResourceControlKind = Literal["matrix-source", "file-source", "folder-source", "member", "members", "image-catalog", "folder-catalog"]
type RectangleGeometryValue = tuple[int, int, int, int]
type SamplingPointValues = tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class SampleRegionRecord:
    """Describe a rectangular selection in source pixel coordinates."""

    pixel_left_position: int
    pixel_top_position: int
    pixel_width_count: int
    pixel_height_count: int
    is_region_enabled: bool = True
    parameter_override_map: dict[str, str | float] | None = None


type SamplingRegionValues = tuple[SampleRegionRecord, ...]


@dataclass(frozen=True, eq=False)
class NodeParameterDescriptor[T]:
    """Describe a typed value, its default and its user-facing constraints."""

    declared_parameter_identifier: str
    parameter_display_label: LocalizedTextValue
    default_parameter_value: T
    minimum_allowed_value: float | None = None
    maximum_allowed_value: float | None = None
    parameter_step_increment: float | None = None
    choice_option_values: tuple[str, ...] = ()
    parameter_description_text: LocalizedTextValue | None = None
    geometry_selection_kind: Literal["rect", "points", "regions"] | None = None
    relative_input_port: NodeInputPort[Any] | None = None
    resource_control_kind: NodeResourceControlKind | None = None
    parameter_summary_text: LocalizedTextValue | None = None
    parameter_tip_texts: tuple[LocalizedTextValue, ...] = ()
    option_display_labels: tuple[LocalizedTextValue, ...] = ()

    @staticmethod
    def create_rectangle_parameter(
        declared_parameter_identifier: str,
        *,
        parameter_display_label: LocalizedTextValue | None = None,
        relative_input_port: NodeInputPort[Path],
        parameter_description_text: LocalizedTextValue | None = None,
        localized_help_record: Any | None = None,
    ) -> "NodeParameterDescriptor[RectangleGeometryValue | None]":
        """Bind a rectangle to the coordinate space of an image input.

        Args:
            declared_parameter_identifier: Stable parameter identifier.
            parameter_display_label: Direct bilingual label used by tests or declarations without resources.
            relative_input_port: Image input defining the coordinate space.
            parameter_description_text: Direct bilingual description for declarations without resources.
            localized_help_record: Software-owned localized parameter help.
        """
        (
            resolved_parameter_label,
            resolved_parameter_summary,
            resolved_parameter_description,
            resolved_parameter_tips,
            _,
        ) = _resolve_localized_help(
            localized_help_record,
            parameter_display_label,
            parameter_description_text,
            (),
        )
        return NodeParameterDescriptor(
            declared_parameter_identifier,
            resolved_parameter_label,
            None,
            parameter_description_text=resolved_parameter_description,
            geometry_selection_kind="rect",
            relative_input_port=relative_input_port,
            parameter_summary_text=resolved_parameter_summary,
            parameter_tip_texts=resolved_parameter_tips,
        )

    @staticmethod
    def create_points_parameter(
        declared_parameter_identifier: str,
        *,
        parameter_display_label: LocalizedTextValue | None = None,
        relative_input_port: NodeInputPort[Path],
        parameter_description_text: LocalizedTextValue | None = None,
        localized_help_record: Any | None = None,
    ) -> "NodeParameterDescriptor[SamplingPointValues | None]":
        """Bind sampling points to the coordinates of an image input.

        Args:
            declared_parameter_identifier: Stable parameter identifier.
            parameter_display_label: Direct bilingual label used by tests or declarations without resources.
            relative_input_port: Image input defining the coordinate space.
            parameter_description_text: Direct bilingual description for declarations without resources.
            localized_help_record: Software-owned localized parameter help.
        """
        (
            resolved_parameter_label,
            resolved_parameter_summary,
            resolved_parameter_description,
            resolved_parameter_tips,
            _,
        ) = _resolve_localized_help(
            localized_help_record,
            parameter_display_label,
            parameter_description_text,
            (),
        )
        return NodeParameterDescriptor(
            declared_parameter_identifier,
            resolved_parameter_label,
            None,
            parameter_description_text=resolved_parameter_description,
            geometry_selection_kind="points",
            relative_input_port=relative_input_port,
            parameter_summary_text=resolved_parameter_summary,
            parameter_tip_texts=resolved_parameter_tips,
        )

    @staticmethod
    def create_regions_parameter(
        declared_parameter_identifier: str,
        *,
        parameter_display_label: LocalizedTextValue | None = None,
        relative_input_port: NodeInputPort[Path],
        parameter_description_text: LocalizedTextValue | None = None,
        localized_help_record: Any | None = None,
    ) -> "NodeParameterDescriptor[SamplingRegionValues | None]":
        """Bind a set of sampling regions to an image input.

        Args:
            declared_parameter_identifier: Stable parameter identifier.
            parameter_display_label: Direct bilingual label used by tests or declarations without resources.
            relative_input_port: Image input defining the coordinate space.
            parameter_description_text: Direct bilingual description for declarations without resources.
            localized_help_record: Software-owned localized parameter help.
        """
        (
            resolved_parameter_label,
            resolved_parameter_summary,
            resolved_parameter_description,
            resolved_parameter_tips,
            _,
        ) = _resolve_localized_help(
            localized_help_record,
            parameter_display_label,
            parameter_description_text,
            (),
        )
        return NodeParameterDescriptor(
            declared_parameter_identifier,
            resolved_parameter_label,
            None,
            parameter_description_text=resolved_parameter_description,
            geometry_selection_kind="regions",
            relative_input_port=relative_input_port,
            parameter_summary_text=resolved_parameter_summary,
            parameter_tip_texts=resolved_parameter_tips,
        )

    @staticmethod
    def create_integer_parameter(
        declared_parameter_identifier: str,
        *,
        parameter_display_label: LocalizedTextValue | None = None,
        default_parameter_value: int,
        minimum_allowed_value: int | None = None,
        maximum_allowed_value: int | None = None,
        parameter_step_increment: int = 1,
        parameter_description_text: LocalizedTextValue | None = None,
        localized_help_record: Any | None = None,
    ) -> "NodeParameterDescriptor[int]":
        """Declare a bounded integer with an integral step.

        Args:
            declared_parameter_identifier: Stable parameter identifier.
            parameter_display_label: Direct bilingual label used without resources.
            default_parameter_value: Default integer value.
            minimum_allowed_value: Optional inclusive lower bound.
            maximum_allowed_value: Optional inclusive upper bound.
            parameter_step_increment: Positive integer increment.
            parameter_description_text: Direct bilingual description used without resources.
            localized_help_record: Software-owned localized parameter help.
        """
        if type(default_parameter_value) is not int:
            raise ValueError(declared_parameter_identifier)
        (
            resolved_parameter_label,
            resolved_parameter_summary,
            resolved_parameter_description,
            resolved_parameter_tips,
            _,
        ) = _resolve_localized_help(
            localized_help_record,
            parameter_display_label,
            parameter_description_text,
            (),
        )
        return NodeParameterDescriptor(
            declared_parameter_identifier,
            resolved_parameter_label,
            default_parameter_value,
            minimum_allowed_value,
            maximum_allowed_value,
            parameter_step_increment,
            parameter_description_text=resolved_parameter_description,
            parameter_summary_text=resolved_parameter_summary,
            parameter_tip_texts=resolved_parameter_tips,
        )

    @staticmethod
    def create_boolean_parameter(
        declared_parameter_identifier: str,
        *,
        parameter_display_label: LocalizedTextValue | None = None,
        is_default_parameter_value: bool,
        parameter_description_text: LocalizedTextValue | None = None,
        localized_help_record: Any | None = None,
    ) -> "NodeParameterDescriptor[bool]":
        """Declare a two-state control.

        Args:
            declared_parameter_identifier: Stable parameter identifier.
            parameter_display_label: Direct bilingual label used without resources.
            is_default_parameter_value: Default Boolean value.
            parameter_description_text: Direct bilingual description used without resources.
            localized_help_record: Software-owned localized parameter help.
        """
        if type(is_default_parameter_value) is not bool:
            raise ValueError(declared_parameter_identifier)
        (
            resolved_parameter_label,
            resolved_parameter_summary,
            resolved_parameter_description,
            resolved_parameter_tips,
            _,
        ) = _resolve_localized_help(
            localized_help_record,
            parameter_display_label,
            parameter_description_text,
            (),
        )
        return NodeParameterDescriptor(
            declared_parameter_identifier,
            resolved_parameter_label,
            is_default_parameter_value,
            parameter_description_text=resolved_parameter_description,
            parameter_summary_text=resolved_parameter_summary,
            parameter_tip_texts=resolved_parameter_tips,
        )

    @staticmethod
    def create_choice_parameter(
        declared_parameter_identifier: str,
        *,
        parameter_display_label: LocalizedTextValue | None = None,
        default_parameter_value: str,
        choice_option_values: tuple[str, ...],
        parameter_description_text: LocalizedTextValue | None = None,
        localized_help_record: Any | None = None,
    ) -> "NodeParameterDescriptor[str]":
        """Declare one choice from a fixed set of options.

        Args:
            declared_parameter_identifier: Stable parameter identifier.
            parameter_display_label: Direct bilingual label used without resources.
            default_parameter_value: Default machine option value.
            choice_option_values: Stable machine option values.
            parameter_description_text: Direct bilingual description used without resources.
            localized_help_record: Software-owned localized parameter help.
        """
        (
            resolved_parameter_label,
            resolved_parameter_summary,
            resolved_parameter_description,
            resolved_parameter_tips,
            resolved_parameter_option_labels,
        ) = _resolve_localized_help(
            localized_help_record,
            parameter_display_label,
            parameter_description_text,
            choice_option_values,
        )
        return NodeParameterDescriptor(
            declared_parameter_identifier,
            resolved_parameter_label,
            default_parameter_value,
            choice_option_values=choice_option_values,
            parameter_description_text=resolved_parameter_description,
            parameter_summary_text=resolved_parameter_summary,
            parameter_tip_texts=resolved_parameter_tips,
            option_display_labels=resolved_parameter_option_labels,
        )

    @staticmethod
    def create_float_parameter(
        declared_parameter_identifier: str,
        *,
        parameter_display_label: LocalizedTextValue | None = None,
        default_parameter_value: float,
        minimum_allowed_value: float | None = None,
        maximum_allowed_value: float | None = None,
        parameter_step_increment: float = 0.01,
        parameter_description_text: LocalizedTextValue | None = None,
        localized_help_record: Any | None = None,
    ) -> "NodeParameterDescriptor[float]":
        """Declare a continuous control with a suggested editing step.

        Args:
            declared_parameter_identifier: Stable parameter identifier.
            parameter_display_label: Direct bilingual label used without resources.
            default_parameter_value: Default floating-point value.
            minimum_allowed_value: Optional inclusive lower bound.
            maximum_allowed_value: Optional inclusive upper bound.
            parameter_step_increment: Suggested positive editing increment.
            parameter_description_text: Direct bilingual description used without resources.
            localized_help_record: Software-owned localized parameter help.
        """
        if type(default_parameter_value) not in (int, float):
            raise ValueError(declared_parameter_identifier)
        (
            resolved_parameter_label,
            resolved_parameter_summary,
            resolved_parameter_description,
            resolved_parameter_tips,
            _,
        ) = _resolve_localized_help(
            localized_help_record,
            parameter_display_label,
            parameter_description_text,
            (),
        )
        return NodeParameterDescriptor(
            declared_parameter_identifier,
            resolved_parameter_label,
            float(default_parameter_value),
            minimum_allowed_value,
            maximum_allowed_value,
            parameter_step_increment,
            parameter_description_text=resolved_parameter_description,
            parameter_summary_text=resolved_parameter_summary,
            parameter_tip_texts=resolved_parameter_tips,
        )

    def __post_init__(self) -> None:
        """Check defaults and constraints when the declaration is created."""
        if self.resource_control_kind is not None:
            if not isinstance(self.default_parameter_value, str) or self.geometry_selection_kind is not None:
                raise ValueError(f"Invalid resource field {self.declared_parameter_identifier}")
        elif self.geometry_selection_kind is not None:
            if (
                self.default_parameter_value is not None
                or self.relative_input_port is None
                or self.relative_input_port.port_media_kind != "image"
            ):
                raise ValueError(f"Invalid geometry parameter {self.declared_parameter_identifier}")
        elif self.relative_input_port is not None:
            raise ValueError(f"Unexpected geometry reference for {self.declared_parameter_identifier}")
        elif isinstance(self.default_parameter_value, str):
            if (
                self.default_parameter_value not in self.choice_option_values
                or len(set(self.choice_option_values)) != len(self.choice_option_values)
            ):
                raise ValueError(self.declared_parameter_identifier)
        elif type(self.default_parameter_value) in (int, float):
            self._validate_numeric_constraints(cast(float, self.default_parameter_value))

    def _validate_numeric_constraints(self, declared_numeric_value: float) -> None:
        """Require finite bounds, an in-range default and a positive step.

        Args:
            declared_numeric_value: Default numeric value checked against the bounds.
        """
        numeric_parameter_values = (
            self.minimum_allowed_value,
            self.maximum_allowed_value,
            self.parameter_step_increment,
            declared_numeric_value,
        )
        if (
            not all(isfinite(x) for x in numeric_parameter_values if x is not None)
            or (self.minimum_allowed_value is not None and self.minimum_allowed_value > declared_numeric_value)
            or (self.maximum_allowed_value is not None and self.maximum_allowed_value < declared_numeric_value)
            or (self.parameter_step_increment is not None and self.parameter_step_increment <= 0)
        ):
            raise ValueError(self.declared_parameter_identifier)


def _resolve_localized_help(
    localized_help_record: Any | None,
    declared_parameter_label: LocalizedTextValue | None,
    declared_parameter_description: LocalizedTextValue | None,
    declared_parameter_options: tuple[str, ...],
) -> tuple[LocalizedTextValue, LocalizedTextValue | None, LocalizedTextValue | None, tuple[LocalizedTextValue, ...], tuple[LocalizedTextValue, ...]]:
    """Resolve optional localized help while retaining direct Text declarations.

    Args:
        localized_help_record: Software-owned localized parameter help.
        declared_parameter_label: Direct bilingual label supplied by the declaration.
        declared_parameter_description: Direct bilingual description supplied by the declaration.
        declared_parameter_options: Declared machine option values.

    Returns:
        Label, summary, description, tips and option labels for one parameter.
    """
    if localized_help_record is None:
        if declared_parameter_label is None:
            raise ValueError("Parameter requires a label or localized help record")
        return declared_parameter_label, None, declared_parameter_description, (), ()
    localized_parameter_label = _read_optional_localized_field(localized_help_record, "label")
    if localized_parameter_label is None:
        raise ValueError("Localized parameter help requires a label")
    localized_parameter_summary = _read_optional_localized_field(localized_help_record, "summary")
    localized_parameter_description = _read_optional_localized_field(localized_help_record, "description")
    localized_parameter_tips = _read_localized_tip_values(localized_help_record)
    localized_parameter_option_labels = _read_localized_option_labels(
        localized_help_record,
        declared_parameter_options,
    )
    return (
        declared_parameter_label or localized_parameter_label,
        localized_parameter_summary,
        declared_parameter_description or localized_parameter_description,
        localized_parameter_tips,
        localized_parameter_option_labels,
    )


def _read_optional_localized_field(
    localized_help_record: Any,
    localized_field_name: str,
) -> LocalizedTextValue | None:
    """Return one optional Text field from a localized help record.

    Args:
        localized_help_record: Software-owned localized parameter help.
        localized_field_name: Attribute name requested from the help record.

    Returns:
        Localized Text field, or None when the resource omits that field.
    """
    try:
        localized_field_value = getattr(localized_help_record, localized_field_name)
    except AttributeError:
        return None
    if not isinstance(localized_field_value, LocalizedTextValue):
        raise ValueError(f"Localized help field {localized_field_name} must be LocalizedTextValue")
    return localized_field_value


def _read_localized_tip_values(localized_help_record: Any) -> tuple[LocalizedTextValue, ...]:
    """Validate and return localized help tips in declaration order.

    Args:
        localized_help_record: Software-owned localized parameter help.

    Returns:
        Localized suggestion texts in declared order.
    """
    try:
        localized_parameter_tips = localized_help_record.tips
    except AttributeError:
        return ()
    if not isinstance(localized_parameter_tips, tuple) or any(
        not isinstance(translated_tip_value, LocalizedTextValue) for translated_tip_value in localized_parameter_tips
    ):
        raise ValueError("Localized help tips must contain LocalizedTextValue records")
    return localized_parameter_tips


def _read_localized_option_labels(
    localized_help_record: Any,
    declared_parameter_options: tuple[str, ...],
) -> tuple[LocalizedTextValue, ...]:
    """Map localized option labels by their machine values.

    Args:
        localized_help_record: Software-owned localized parameter help.
        declared_parameter_options: Declared machine option values.

    Returns:
        Localized option labels in the declared option order.
    """
    if not declared_parameter_options:
        return ()
    try:
        localized_option_mapping = localized_help_record.options
    except AttributeError:
        return ()
    localized_option_labels: list[LocalizedTextValue] = []
    for declared_option_value in declared_parameter_options:
        try:
            translated_option_label = localized_option_mapping[declared_option_value]
        except KeyError as missing_option_error:
            raise ValueError(f"Missing localized option label for {declared_option_value}") from missing_option_error
        if not isinstance(translated_option_label, LocalizedTextValue):
            raise ValueError(f"Localized option label for {declared_option_value} must be LocalizedTextValue")
        localized_option_labels.append(translated_option_label)
    return tuple(localized_option_labels)
