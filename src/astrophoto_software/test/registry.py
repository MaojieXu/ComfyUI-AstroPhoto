"""Register the arithmetic examples once, including the execution endpoint."""

from .nodes import add, average, multiply, result

NODES = (multiply.NODE, add.NODE, average.NODE, result.NODE)
