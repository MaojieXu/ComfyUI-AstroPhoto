"""Structured diagnostics shared by independent syntax checks."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Diagnostic:
    """Describe one rule violation at a repository-relative position."""

    path: str
    line: int
    rule: str
    symbol: str
    message: str
    evidence: str = "E0"

    def __str__(self) -> str:
        """Render a clickable source position."""
        return f"{self.path}:{self.line}: {self.rule} [{self.evidence}] {self.symbol} - {self.message}"
