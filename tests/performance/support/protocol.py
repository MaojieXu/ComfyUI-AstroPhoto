"""Shared protocol lifecycle, headers and public projection helpers for benchmarks."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from hashlib import sha256
from pathlib import Path
from typing import Any

from fastmcp import Client
from pydantic import BaseModel
from tests.performance.support.async_bridge import BenchmarkEventLoopRunner
from tests.support.http import (
    build_application_headers,
    create_route_test_client,
    open_isolated_application,
)

from astrophoto.api.registry import build_http_routes

PUBLIC_DYNAMIC_FIELDS = frozenset(
    {
        "request_id",
        "created_at_utc",
        "updated_at_utc",
        "expires_at_utc",
    }
)
PUBLIC_OPAQUE_REFERENCE_FIELDS = frozenset({"next_cursor"})


def _normalize_public_projection(
    public_projection_value: object,
    *,
    should_mask_protocol_references: bool,
) -> object:
    """Convert one public result into a stable JSON-compatible projection.

    Args:
        public_projection_value: Service model, decoded JSON value or primitive.
        should_mask_protocol_references: Whether randomized wire references are masked.

    Returns:
        Projection with dynamic fields removed and protocol references normalized.
    """
    if isinstance(public_projection_value, BaseModel):
        dumped_model_value = public_projection_value.model_dump(
            mode="json",
            by_alias=True,
            exclude_unset=True,
            warnings="error",
        )
        return _normalize_public_projection(
            dumped_model_value,
            should_mask_protocol_references=should_mask_protocol_references,
        )
    if isinstance(public_projection_value, dict):
        normalized_values_by_field: dict[str, object] = {}
        for mapping_entry_key, mapping_entry_value in public_projection_value.items():
            if mapping_entry_key in PUBLIC_DYNAMIC_FIELDS:
                continue
            if should_mask_protocol_references and mapping_entry_key in PUBLIC_OPAQUE_REFERENCE_FIELDS:
                normalized_values_by_field[mapping_entry_key] = None if mapping_entry_value is None else "<protocol-reference>"
                continue
            normalized_values_by_field[mapping_entry_key] = _normalize_public_projection(
                mapping_entry_value,
                should_mask_protocol_references=should_mask_protocol_references,
            )
        return normalized_values_by_field
    if isinstance(public_projection_value, (list, tuple)):
        normalized_sequence_entries: list[object] = []
        for sequence_entry_value in public_projection_value:
            normalized_sequence_entries.append(
                _normalize_public_projection(
                    sequence_entry_value,
                    should_mask_protocol_references=should_mask_protocol_references,
                )
            )
        return normalized_sequence_entries
    return public_projection_value


def calculate_public_projection_fingerprint(
    public_projection_value: object,
    *,
    should_mask_protocol_references: bool = False,
) -> str:
    """Return a canonical SHA-256 fingerprint for one public JSON projection.

    Args:
        public_projection_value: Service model, decoded response or structured payload.
        should_mask_protocol_references: Whether randomized MCP references are masked.

    Returns:
        SHA-256 digest of the normalized public projection.
    """
    normalized_public_projection = _normalize_public_projection(
        public_projection_value,
        should_mask_protocol_references=should_mask_protocol_references,
    )
    canonical_projection_bytes = json.dumps(
        normalized_public_projection,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return sha256(canonical_projection_bytes).hexdigest()


@asynccontextmanager
async def open_http_application(
    benchmark_root_path: Path,
    route_group_names: tuple[str, ...] | None = None,
) -> AsyncIterator[tuple[Any, Any, dict[str, str]]]:
    """Open an isolated application and official HTTP route client together.

    Args:
        benchmark_root_path: Temporary data home owned by one benchmark trial.
        route_group_names: Optional explicit route groups registered on the test host.

    Yields:
        The running application, HTTP test client, and validated protocol headers.
    """
    async with open_isolated_application(benchmark_root_path) as running_application_instance:
        protocol_request_headers = build_application_headers(running_application_instance)
        registered_route_definitions = build_http_routes(
            running_application_instance,
            selected_group_names=route_group_names,
        )
        async with create_route_test_client(
            *registered_route_definitions,
            application_runtime_context=running_application_instance.application_runtime_context,
        ) as http_test_client:
            yield running_application_instance, http_test_client, protocol_request_headers


@asynccontextmanager
async def open_mcp_application(
    benchmark_root_path: Path,
    *,
    workflow_browser_service=None,
) -> AsyncIterator[tuple[Any, Any, str]]:
    """Open an isolated application and a real Streamable HTTP MCP client together.

    Args:
        benchmark_root_path: Temporary data home owned by one benchmark trial.
        workflow_browser_service: Optional workflow browser bridge assigned before startup.

    Yields:
        The running application, MCP client, and listener endpoint URL.
    """
    async with open_isolated_application(
        benchmark_root_path,
        should_enable_mcp_listener=True,
        workflow_browser_service=workflow_browser_service,
    ) as running_application_instance:
        mcp_listener_instance = running_application_instance.mcp_listener_controller
        assert mcp_listener_instance is not None
        assert running_application_instance.library_storage_manager.library_lifecycle_status == "ready"
        assert running_application_instance.library_storage_manager.library_instance_identifier is not None
        listener_details_snapshot = mcp_listener_instance.read_listener_details()
        listener_endpoint_url = listener_details_snapshot.listener_service_url
        assert listener_endpoint_url is not None
        async with Client(listener_endpoint_url) as mcp_protocol_client:
            yield running_application_instance, mcp_protocol_client, listener_endpoint_url


@contextmanager
def run_http_application(
    benchmark_root_path: Path,
    asyncio_event_bridge: BenchmarkEventLoopRunner,
    route_group_names: tuple[str, ...] | None = None,
) -> Iterator[tuple[Any, Any, dict[str, str]]]:
    """Run an async HTTP application lifecycle from synchronous benchmark code.

    Args:
        benchmark_root_path: Temporary data home owned by one benchmark trial.
        asyncio_event_bridge: Event loop bridge used for this benchmark trial.
        route_group_names: Optional explicit route groups registered on the test host.

    Yields:
        The running application, HTTP test client, and validated protocol headers.
    """
    application_lifecycle_context = open_http_application(benchmark_root_path, route_group_names)
    running_application_instance, http_test_client, protocol_request_headers = asyncio_event_bridge.run_coroutine_to_completion(
        application_lifecycle_context.__aenter__()
    )
    try:
        yield running_application_instance, http_test_client, protocol_request_headers
    finally:
        asyncio_event_bridge.run_coroutine_to_completion(application_lifecycle_context.__aexit__(None, None, None))


@contextmanager
def run_mcp_application(
    benchmark_root_path: Path,
    asyncio_event_bridge: BenchmarkEventLoopRunner,
    *,
    workflow_browser_service=None,
) -> Iterator[tuple[Any, Any, str]]:
    """Run an async MCP application lifecycle from synchronous benchmark code.

    Args:
        benchmark_root_path: Temporary data home owned by one benchmark trial.
        asyncio_event_bridge: Event loop bridge used for this benchmark trial.
        workflow_browser_service: Optional workflow browser bridge assigned before startup.

    Yields:
        The running application, MCP client, and listener endpoint URL.
    """
    application_lifecycle_context = open_mcp_application(
        benchmark_root_path,
        workflow_browser_service=workflow_browser_service,
    )
    running_application_instance, mcp_protocol_client, listener_endpoint_url = asyncio_event_bridge.run_coroutine_to_completion(
        application_lifecycle_context.__aenter__()
    )
    try:
        yield running_application_instance, mcp_protocol_client, listener_endpoint_url
    finally:
        asyncio_event_bridge.run_coroutine_to_completion(application_lifecycle_context.__aexit__(None, None, None))
