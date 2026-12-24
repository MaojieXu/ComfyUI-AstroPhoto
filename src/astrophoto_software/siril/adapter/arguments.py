"""Validate typed node values before rendering fixed Siril command arguments."""

from math import isfinite
from numbers import Real


def finite_number(name: str, value: object) -> float:
    """Reject non-numeric and non-finite command values."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} must be a number")
    number = float(value)
    if not isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def ranged_number(
    name: str,
    value: object,
    *,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float:
    """Require a finite number inside the parameter bounds."""
    number = finite_number(name, value)
    if minimum is not None and number < minimum:
        raise ValueError(f"{name} must be at least {minimum:g}")
    if maximum is not None and number > maximum:
        raise ValueError(f"{name} must be at most {maximum:g}")
    return number


def ranged_integer(
    name: str,
    value: object,
    *,
    minimum: int | None = None,
    maximum: int | None = None,
) -> int:
    """Require an integer inside the parameter bounds."""
    if type(value) is not int:
        raise TypeError(f"{name} must be an integer")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be at least {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be at most {maximum}")
    return value


def boolean_value(name: str, value: object) -> bool:
    """Require a boolean before constructing a command flag."""
    if type(value) is not bool:
        raise TypeError(f"{name} must be a boolean")
    return value


def choice_value(name: str, value: object, options: tuple[str, ...]) -> str:
    """Select one permitted command argument."""
    if not isinstance(value, str) or value not in options:
        raise ValueError(f"Unsupported {name}")
    return value
