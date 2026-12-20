"""Lazy scenario discovery for the unified benchmark command."""

from __future__ import annotations

import importlib

from .scenario import Scenario

SCENARIO_MODULES = (
    "benchmark.storage.fits_import",
    "benchmark.storage.io_operations",
    "benchmark.storage.media_formats",
    "benchmark.storage.image_import_matrix",
    "benchmark.database.business",
    "benchmark.workflow.media_lifecycle",
    "benchmark.workflow.preview_service",
    "benchmark.workflow.service_actions",
    "benchmark.workflow.media_repair",
    "benchmark.http.business",
    "benchmark.http.management",
    "benchmark.mcp.business",
    "benchmark.mcp.management",
    "benchmark.frontend.business",
    "benchmark.journeys.host_business",
)


def load_scenarios() -> list[Scenario]:
    scenarios: list[Scenario] = []
    seen: set[str] = set()
    for module_name in SCENARIO_MODULES:
        module = importlib.import_module(module_name)
        values = getattr(module, "SCENARIOS", ())
        if not isinstance(values, (tuple, list)):
            raise TypeError(f"{module_name}.SCENARIOS must be a sequence")
        for scenario in values:
            if not isinstance(scenario, Scenario):
                raise TypeError(f"{module_name} exposed a non-Scenario value")
            if scenario.id in seen:
                raise ValueError(f"Duplicate scenario id: {scenario.id}")
            seen.add(scenario.id)
            scenarios.append(scenario)
    return scenarios
