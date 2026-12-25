"""Declare typed node controls and validate their ranges and defaults."""

from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any, Literal, cast

from .locales import Text
from .ports import Input

type ResourceControl = Literal["matrix-source", "file-source", "folder-source", "member", "members", "image-catalog", "folder-catalog"]
type Rect = tuple[int, int, int, int]
type Points = tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class Region:
    """Describe a rectangular selection in source pixel coordinates."""

    x: int
    y: int
    width: int
    height: int
    enabled: bool = True
    override: dict[str, str | float] | None = None


type Regions = tuple[Region, ...]


@dataclass(frozen=True, eq=False)
class Parameter[T]:
    """Describe a typed value, its default and its user-facing constraints."""

    id: str
    label: Text
    default: T
    min: float | None = None
    max: float | None = None
    step: float | None = None
    options: tuple[str, ...] = ()
    description: Text | None = None
    geometry: Literal["rect", "points", "regions"] | None = None
    relative_to: Input[Any] | None = None
    resource: ResourceControl | None = None
    summary: Text | None = None
    tips: tuple[Text, ...] = ()
    option_labels: tuple[Text, ...] = ()

    @staticmethod
    def rect(
        id: str,
        *,
        label: Text | None = None,
        relative_to: Input[Path],
        description: Text | None = None,
        localized_help_record: Any | None = None,
    ) -> "Parameter[Rect | None]":
        """Bind a rectangle to the coordinate space of an image input.

        Args:
            id: Stable parameter identifier.
            label: Direct bilingual label used by tests or declarations without resources.
            relative_to: Image input defining the coordinate space.
            description: Direct bilingual description for declarations without resources.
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
            label,
            description,
            (),
        )
        return Parameter(
            id,
            resolved_parameter_label,
            None,
            description=resolved_parameter_description,
            geometry="rect",
            relative_to=relative_to,
            summary=resolved_parameter_summary,
            tips=resolved_parameter_tips,
        )

    @staticmethod
    def points(
        id: str,
        *,
        label: Text | None = None,
        relative_to: Input[Path],
        description: Text | None = None,
        localized_help_record: Any | None = None,
    ) -> "Parameter[Points | None]":
        """Bind sampling points to the coordinates of an image input.

        Args:
            id: Stable parameter identifier.
            label: Direct bilingual label used by tests or declarations without resources.
            relative_to: Image input defining the coordinate space.
            description: Direct bilingual description for declarations without resources.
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
            label,
            description,
            (),
        )
        return Parameter(
            id,
            resolved_parameter_label,
            None,
            description=resolved_parameter_description,
            geometry="points",
            relative_to=relative_to,
            summary=resolved_parameter_summary,
            tips=resolved_parameter_tips,
        )

    @staticmethod
    def regions(
        id: str,
        *,
        label: Text | None = None,
        relative_to: Input[Path],
        description: Text | None = None,
        localized_help_record: Any | None = None,
    ) -> "Parameter[Regions | None]":
        """Bind a set of sampling regions to an image input.

        Args:
            id: Stable parameter identifier.
            label: Direct bilingual label used by tests or declarations without resources.
            relative_to: Image input defining the coordinate space.
            description: Direct bilingual description for declarations without resources.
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
            label,
            description,
            (),
        )
        return Parameter(
            id,
            resolved_parameter_label,
            None,
            description=resolved_parameter_description,
            geometry="regions",
            relative_to=relative_to,
            summary=resolved_parameter_summary,
            tips=resolved_parameter_tips,
        )

    @staticmethod
    def integer(
        id: str,
        *,
        label: Text | None = None,
        default: int,
        min: int | None = None,
        max: int | None = None,
        step: int = 1,
        description: Text | None = None,
        localized_help_record: Any | None = None,
    ) -> "Parameter[int]":
        """Declare a bounded integer with an integral step.

        Args:
            id: Stable parameter identifier.
            label: Direct bilingual label used without resources.
            default: Default integer value.
            min: Optional inclusive lower bound.
            max: Optional inclusive upper bound.
            step: Positive integer increment.
            description: Direct bilingual description used without resources.
            localized_help_record: Software-owned localized parameter help.
        """
        if type(default) is not int:
            raise ValueError(id)
        (
            resolved_parameter_label,
            resolved_parameter_summary,
            resolved_parameter_description,
            resolved_parameter_tips,
            _,
        ) = _resolve_localized_help(
            localized_help_record,
            label,
            description,
            (),
        )
        return Parameter(
            id,
            resolved_parameter_label,
            default,
            min,
            max,
            step,
            description=resolved_parameter_description,
            summary=resolved_parameter_summary,
            tips=resolved_parameter_tips,
        )

    @staticmethod
    def boolean(
        id: str,
        *,
        label: Text | None = None,
        default: bool,
        description: Text | None = None,
        localized_help_record: Any | None = None,
    ) -> "Parameter[bool]":
        """Declare a two-state control.

        Args:
            id: Stable parameter identifier.
            label: Direct bilingual label used without resources.
            default: Default Boolean value.
            description: Direct bilingual description used without resources.
            localized_help_record: Software-owned localized parameter help.
        """
        if type(default) is not bool:
            raise ValueError(id)
        (
            resolved_parameter_label,
            resolved_parameter_summary,
            resolved_parameter_description,
            resolved_parameter_tips,
            _,
        ) = _resolve_localized_help(
            localized_help_record,
            label,
            description,
            (),
        )
        return Parameter(
            id,
            resolved_parameter_label,
            default,
            description=resolved_parameter_description,
            summary=resolved_parameter_summary,
            tips=resolved_parameter_tips,
        )

    @staticmethod
    def choice(
        id: str,
        *,
        label: Text | None = None,
        default: str,
        options: tuple[str, ...],
        description: Text | None = None,
        localized_help_record: Any | None = None,
    ) -> "Parameter[str]":
        """Declare one choice from a fixed set of options.

        Args:
            id: Stable parameter identifier.
            label: Direct bilingual label used without resources.
            default: Default machine option value.
            options: Stable machine option values.
            description: Direct bilingual description used without resources.
            localized_help_record: Software-owned localized parameter help.
        """
        (
            resolved_parameter_label,
            resolved_parameter_summary,
            resolved_parameter_description,
            resolved_parameter_tips,
            resolved_parameter_option_labels,
        ) = _resolve_localized_help(localized_help_record, label, description, options)
        return Parameter(
            id,
            resolved_parameter_label,
            default,
            options=options,
            description=resolved_parameter_description,
            summary=resolved_parameter_summary,
            tips=resolved_parameter_tips,
            option_labels=resolved_parameter_option_labels,
        )

    @staticmethod
    def float(
        id: str,
        *,
        label: Text | None = None,
        default: float,
        min: float | None = None,
        max: float | None = None,
        step: float = 0.01,
        description: Text | None = None,
        localized_help_record: Any | None = None,
    ) -> "Parameter[float]":
        """Declare a continuous control with a suggested editing step.

        Args:
            id: Stable parameter identifier.
            label: Direct bilingual label used without resources.
            default: Default floating-point value.
            min: Optional inclusive lower bound.
            max: Optional inclusive upper bound.
            step: Suggested positive editing increment.
            description: Direct bilingual description used without resources.
            localized_help_record: Software-owned localized parameter help.
        """
        if type(default) not in (int, float):
            raise ValueError(id)
        (
            resolved_parameter_label,
            resolved_parameter_summary,
            resolved_parameter_description,
            resolved_parameter_tips,
            _,
        ) = _resolve_localized_help(
            localized_help_record,
            label,
            description,
            (),
        )
        return Parameter(
            id,
            resolved_parameter_label,
            float(default),
            min,
            max,
            step,
            description=resolved_parameter_description,
            summary=resolved_parameter_summary,
            tips=resolved_parameter_tips,
        )

    def __post_init__(self) -> None:
        """Check defaults and constraints when the declaration is created."""
        if self.resource is not None:
            if not isinstance(self.default, str) or self.geometry is not None:
                raise ValueError(f"Invalid resource field {self.id}")
        elif self.geometry is not None:
            if self.default is not None or self.relative_to is None or self.relative_to.kind != "image":
                raise ValueError(f"Invalid geometry parameter {self.id}")
        elif self.relative_to is not None:
            raise ValueError(f"Unexpected geometry reference for {self.id}")
        elif isinstance(self.default, str):
            if self.default not in self.options or len(set(self.options)) != len(self.options):
                raise ValueError(self.id)
        elif type(self.default) in (int, float):
            self._validate_numeric_constraints(cast(float, self.default))

    def _validate_numeric_constraints(self, declared_numeric_value: float) -> None:
        """Require finite bounds, an in-range default and a positive step.

        Args:
            declared_numeric_value: Default numeric value checked against the bounds.
        """
        numeric_parameter_values = (self.min, self.max, self.step, declared_numeric_value)
        if (
            not all(isfinite(x) for x in numeric_parameter_values if x is not None)
            or (self.min is not None and self.min > declared_numeric_value)
            or (self.max is not None and self.max < declared_numeric_value)
            or (self.step is not None and self.step <= 0)
        ):
            raise ValueError(self.id)


def _resolve_localized_help(
    localized_help_record: Any | None,
    declared_parameter_label: Text | None,
    declared_parameter_description: Text | None,
    declared_parameter_options: tuple[str, ...],
) -> tuple[Text, Text | None, Text | None, tuple[Text, ...], tuple[Text, ...]]:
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
) -> Text | None:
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
    if not isinstance(localized_field_value, Text):
        raise ValueError(f"Localized help field {localized_field_name} must be Text")
    return localized_field_value


def _read_localized_tip_values(localized_help_record: Any) -> tuple[Text, ...]:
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
        not isinstance(translated_tip_value, Text) for translated_tip_value in localized_parameter_tips
    ):
        raise ValueError("Localized help tips must contain Text values")
    return localized_parameter_tips


def _read_localized_option_labels(
    localized_help_record: Any,
    declared_parameter_options: tuple[str, ...],
) -> tuple[Text, ...]:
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
    localized_option_labels: list[Text] = []
    for declared_option_value in declared_parameter_options:
        try:
            translated_option_label = localized_option_mapping[declared_option_value]
        except KeyError as missing_option_error:
            raise ValueError(f"Missing localized option label for {declared_option_value}") from missing_option_error
        if not isinstance(translated_option_label, Text):
            raise ValueError(f"Localized option label for {declared_option_value} must be Text")
        localized_option_labels.append(translated_option_label)
    return tuple(localized_option_labels)
