"""Discover production coverage denominators from registrations, assembly and pages."""

from __future__ import annotations

import dataclasses
import inspect
import re
from pathlib import Path
from typing import Any, get_type_hints
from types import SimpleNamespace

from astrophoto_new.api import registry as api_registry
from astrophoto_new.api.router import BASE
from astrophoto_new.domain.operations import MEDIA_OPERATION_KINDS
from astrophoto_new.mcp.registry import build_catalog
from astrophoto_new.services import Services

from .nodes import NODE_INVENTORY

ROOT = Path(__file__).resolve().parents[2]

_MEDIA_SERVICE_FUNCTIONS = (
    ("astrophoto_new.services.media.access", ("capabilities", "open_folder", "resolve_files")),
    ("astrophoto_new.services.media.imports.preview", ("preview", "read_plan", "revoke_plan")),
    ("astrophoto_new.services.media.imports.commit", ("commit",)),
    ("astrophoto_new.services.media.imports.retry", ("retry_import",)),
    ("astrophoto_new.services.media.imports.uploads", ("begin_upload", "finish_upload", "release_uploads")),
    (
        "astrophoto_new.services.media.receipts",
        ("operation_page", "operation_detail", "lookup_operation", "import_receipt", "export_receipt"),
    ),
    ("astrophoto_new.services.media.operations", ("cancel",)),
    ("astrophoto_new.services.media.exports.export", ("export_destination", "export_asset")),
    ("astrophoto_new.services.media.exports.verification", ("verify_export",)),
    ("astrophoto_new.services.media.deletion", ("deletion_impact", "delete")),
    ("astrophoto_new.services.media.frame_deletion", ("frame_deletion_impact", "delete_frame")),
    ("astrophoto_new.services.media.repair", ("repair_file",)),
)

_KEY_FILE_OPERATIONS = (
    ("source.inspect", "source", "source metadata and identity inspection"),
    ("source.read", "source", "decode or copy read from external source"),
    ("upload.write", "upload", "bounded upload write and fsync"),
    ("conversion.encode", "conversion", "decoder and FITS/SER encoder"),
    ("staging.write", "staging", "private stage write and flush/fsync"),
    ("publication.publish", "publish", "verified final directory publication"),
    ("copy.library", "copy", "library image/sequence copy"),
    ("append.sequence", "append", "sequence append checkpoints"),
    ("export.copy", "export", "authorized export destination copy"),
    ("asset.rename", "rename", "asset directory rename"),
    ("file.reassociate", "reassociate", "repair and replacement binding"),
    ("asset.delete", "delete", "asset or frame removal"),
    ("recovery.restore", "recover", "startup/interrupted recovery"),
    ("cleanup.remove", "cleanup", "failed/cancelled/unpublished cleanup"),
)

_FRONTEND_OPERATIONS = (
    "ui.workbench.ready",
    "ui.page.switch",
    "ui.equipment.search",
    "ui.equipment.filter",
    "ui.equipment.edit",
    "ui.asset.search",
    "ui.asset.filter",
    "ui.asset.scroll",
    "ui.sequence.expand",
    "ui.preview.open",
    "ui.task.refresh",
    "ui.remount.cleanup",
)

_TASK_BRANCHES = (
    "import.new",
    "import.append",
    "import.retry",
    "import.cancel",
    "import.recovery",
    "export.run",
    "delete.asset",
    "delete.frame",
    "repair.run",
)


class _InventoryListener:
    def details(self):
        return None

    def summary(self):
        return SimpleNamespace(status="stopped")

    async def retry(self):
        return SimpleNamespace(status="stopped")


class _InventoryApp:
    production_services = True
    stopping = False
    listener = _InventoryListener()
    storage = SimpleNamespace(instance_id="inventory", status="ready")
    runtime = SimpleNamespace(runtime_id="inventory")


def _route_path(route: Any) -> str:
    return f"{route.method} {BASE}{route.path}"


def _discover_http() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for group, factory in api_registry._GROUPS.items():
        for route in factory():
            key = _route_path(route)
            if key in seen:
                continue
            seen.add(key)
            rows.append({"key": key, "group": group, "source": "src/astrophoto_new/api/registry.py"})
    for route in api_registry.build_routes(_InventoryApp()):
        key = _route_path(route)
        if key in seen:
            continue
        seen.add(key)
        rows.append({"key": key, "group": "runtime", "source": "src/astrophoto_new/api/routes/status.py"})
    return sorted(rows, key=lambda row: row["key"])


def _discover_mcp() -> dict[str, list[dict[str, Any]]]:
    catalog = build_catalog(_InventoryApp())
    operations = []
    for category in sorted(catalog._categories):
        described = catalog.describe(category)
        for tool in described["tools"]:
            operations.append(
                {
                    "key": f"{category}.{tool['name']}",
                    "category": category,
                    "source": "src/astrophoto_new/mcp/operations",
                }
            )
    public = [
        {"key": name, "source": "src/astrophoto_new/mcp/entrypoints.py"}
        for name in ("usage_guide", "list_tool_categories", "list_category_tools", "call_tool")
    ]
    skills = [
        {"key": path.parent.name, "source": path.relative_to(ROOT).as_posix()}
        for path in sorted((ROOT / "src/astrophoto_new/mcp/skills").glob("*/SKILL.md"))
    ]
    return {"operations": sorted(operations, key=lambda row: row["key"]), "public": public, "skills": skills}


def _discover_services() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    service_types = get_type_hints(Services)
    for field in dataclasses.fields(Services):
        class_ = service_types[field.name]
        for name, _member in inspect.getmembers(class_, inspect.isfunction):
            if name.startswith("_"):
                continue
            key = f"{field.name}.{name}"
            if key in seen:
                continue
            seen.add(key)
            rows.append(
                {
                    "key": key,
                    "owner": field.name,
                    "source": f"src/{class_.__module__.replace('.', '/')}.py",
                }
            )
    import importlib

    for module_name, names in _MEDIA_SERVICE_FUNCTIONS:
        module = importlib.import_module(module_name)
        for name in names:
            function = getattr(module, name)
            if not callable(function):
                raise TypeError(f"Expected callable: {module_name}.{name}")
            key = f"media.{module_name.rsplit('.', 1)[-1]}.{name}"
            if key in seen:
                continue
            seen.add(key)
            rows.append(
                {
                    "key": key,
                    "owner": "media",
                    "source": f"src/{module_name.replace('.', '/')}.py",
                }
            )
    return sorted(rows, key=lambda row: row["key"])


def _frontend_pages() -> list[dict[str, Any]]:
    sidebar = (ROOT / "src/frontend_new/src/features/sidebar/Sidebar.vue").read_text(encoding="utf8")
    sidebar_match = re.search(r"const tabs = \[(.*?)\] as const", sidebar, re.S)
    if not sidebar_match:
        raise RuntimeError("Frontend page registration shape changed")
    tabs = re.findall(r"'([^']+)'", sidebar_match.group(1))
    pages = [{"key": f"page.{name}", "source": "src/frontend_new/src/features/sidebar/Sidebar.vue"} for name in tabs]
    pages.extend(
        [
            {"key": "page.settings", "source": "src/frontend_new/src/features/settings/SettingsPage.vue"},
            {"key": "page.taskbar", "source": "src/frontend_new/src/features/tasks/TaskBar.vue"},
            {"key": "page.mcp-connection", "source": "src/frontend_new/src/features/mcp/components/McpConnectionPopover.vue"},
        ]
    )
    return pages


def build_inventory() -> dict[str, Any]:
    http = _discover_http()
    mcp = _discover_mcp()
    pages = _frontend_pages()
    services = _discover_services()
    route_groups = {row["group"] for row in http}
    business: list[dict[str, Any]] = []

    def add_business(key: str, present: bool, source: str) -> None:
        if present:
            business.append({"key": key, "source": source})

    add_business("business.startup", any(row["group"] == "runtime" for row in http), "api/routes/status.py")
    add_business("business.equipment", "equipment" in route_groups, "api/registry.py#equipment")
    add_business("business.equipment_setups", "equipment_setups" in route_groups, "api/registry.py#equipment_setups")
    add_business(
        "business.assets",
        bool({"assets", "asset_edit", "asset_frame_exclusion", "asset_relations", "asset_statistics"} & route_groups),
        "api/registry.py#assets",
    )
    add_business("business.import", "asset_import" in route_groups, "api/registry.py#asset_import")
    add_business("business.export", "asset_export" in route_groups, "api/registry.py#asset_export")
    add_business("business.preview", "asset_preview" in route_groups, "api/registry.py#asset_preview")
    add_business("business.projects", "projects" in route_groups, "api/registry.py#projects")
    add_business("business.tasks", "tasks" in route_groups, "api/registry.py#tasks")
    tasks = [
        {"key": f"task.{kind}", "source": "src/astrophoto_new/domain/operations.py"} for kind in MEDIA_OPERATION_KINDS if kind != "publish"
    ]
    tasks.extend({"key": f"task.{branch}", "source": "src/astrophoto_new/services/media"} for branch in _TASK_BRANCHES)
    return {
        "schema_version": 1,
        "sources": {
            "business": "formal service assembly, API capability groups, frontend pages and current Feature",
            "http": "api.registry._GROUPS plus runtime listener routes",
            "mcp": "build_catalog production operations plus public tools and bundled skills",
            "services": "Services dataclass and explicit public media operation callers",
            "file_operations": "media storage lifecycle operations",
            "tasks": "MediaOperationKind and actual import/append/retry/cancel/export/delete/repair branches",
            "frontend_pages": "Sidebar.vue registrations",
            "internal_nodes": "M01 node manifest checked against production call sites",
        },
        "business_modules": business,
        "http_routes": http,
        "mcp_operations": mcp["operations"],
        "mcp_public_entries": mcp["public"],
        "mcp_skills": mcp["skills"],
        "services": services,
        "file_operations": [{"key": key, "stage": stage, "description": description} for key, stage, description in _KEY_FILE_OPERATIONS],
        "task_types": tasks,
        "exclusions": [
            {
                "key": "task.publish",
                "reason": "MediaOperationKind reserves the literal, but production code has no publish operation caller",
            }
        ],
        "frontend_pages": pages,
        "frontend_operations": [{"key": key, "source": "src/frontend_new/src/features"} for key in _FRONTEND_OPERATIONS],
        "internal_nodes": list(NODE_INVENTORY),
    }
