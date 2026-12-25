"""Validate typed node values before rendering fixed Siril command arguments."""

from math import isfinite
from numbers import Real


def validate_finite_number(command_parameter_name: str, command_parameter_value: object) -> float:
    """Convert one node parameter into a finite number for a command argument.

    Args:
        command_parameter_name: Node parameter label included in validation errors.
        command_parameter_value: Node value expected to be a non-boolean real number.

    Returns:
        Finite floating-point command argument converted from the node value.

    Raises:
        TypeError: The node value is boolean or not a real number.
        ValueError: The converted number is not finite.
    """
    if isinstance(command_parameter_value, bool) or not isinstance(command_parameter_value, Real):
        raise TypeError(f"{command_parameter_name} must be a number")
    finite_command_number = float(command_parameter_value)
    if not isfinite(finite_command_number):
        raise ValueError(f"{command_parameter_name} must be finite")
    return finite_command_number


def validate_ranged_number(
    command_parameter_name: str,
    command_parameter_value: object,
    *,
    minimum_parameter_value: float | None = None,
    maximum_parameter_value: float | None = None,
) -> float:
    """Validate a finite node number against optional inclusive bounds.

    Args:
        command_parameter_name: Node parameter label included in validation errors.
        command_parameter_value: Node value expected to be a non-boolean real number.
        minimum_parameter_value: Smallest accepted value, or None when unbounded below.
        maximum_parameter_value: Largest accepted value, or None when unbounded above.

    Returns:
        Finite floating-point command argument within the configured bounds.

    Raises:
        ValueError: The converted number is non-finite or outside the bounds.
    """
    finite_command_number = validate_finite_number(command_parameter_name, command_parameter_value)
    if minimum_parameter_value is not None and finite_command_number < minimum_parameter_value:
        raise ValueError(f"{command_parameter_name} must be at least {minimum_parameter_value:g}")
    if maximum_parameter_value is not None and finite_command_number > maximum_parameter_value:
        raise ValueError(f"{command_parameter_name} must be at most {maximum_parameter_value:g}")
    return finite_command_number


def validate_ranged_integer(
    command_parameter_name: str,
    command_parameter_value: object,
    *,
    minimum_parameter_value: int | None = None,
    maximum_parameter_value: int | None = None,
) -> int:
    """Validate an exact integer node value against optional inclusive bounds.

    Args:
        command_parameter_name: Node parameter label included in validation errors.
        command_parameter_value: Node value expected to be an exact integer.
        minimum_parameter_value: Smallest accepted value, or None when unbounded below.
        maximum_parameter_value: Largest accepted value, or None when unbounded above.

    Returns:
        The validated integer command argument without conversion.

    Raises:
        TypeError: The node value is not an exact integer.
        ValueError: The integer lies outside the configured bounds.
    """
    if type(command_parameter_value) is not int:
        raise TypeError(f"{command_parameter_name} must be an integer")
    if minimum_parameter_value is not None and command_parameter_value < minimum_parameter_value:
        raise ValueError(f"{command_parameter_name} must be at least {minimum_parameter_value}")
    if maximum_parameter_value is not None and command_parameter_value > maximum_parameter_value:
        raise ValueError(f"{command_parameter_name} must be at most {maximum_parameter_value}")
    return command_parameter_value


def ensure_boolean_value(command_parameter_name: str, command_parameter_value: object) -> bool:
    """Validate an exact boolean node value before building a command flag.

    Args:
        command_parameter_name: Node parameter label included in validation errors.
        command_parameter_value: Node value expected to be a boolean.

    Returns:
        The validated boolean command flag value.

    Raises:
        TypeError: The node value is not an exact boolean.
    """
    if type(command_parameter_value) is not bool:
        raise TypeError(f"{command_parameter_name} must be a boolean")
    return command_parameter_value


def validate_choice_value(
    command_parameter_name: str,
    command_parameter_value: object,
    allowed_argument_options: tuple[str, ...],
) -> str:
    """Validate one string node value against the permitted command arguments.

    Args:
        command_parameter_name: Node parameter label included in validation errors.
        command_parameter_value: Node value expected to be one option string.
        allowed_argument_options: Exact Siril command arguments accepted for this parameter.

    Returns:
        The selected command argument string.

    Raises:
        ValueError: The node value is not a permitted command argument string.
    """
    if (
        not isinstance(command_parameter_value, str)
        or command_parameter_value not in allowed_argument_options
    ):
        raise ValueError(f"Unsupported {command_parameter_name}")
    return command_parameter_value
