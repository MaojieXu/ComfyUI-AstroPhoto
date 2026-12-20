"""Explicit M01 internal-node denominator with evidence matchers."""

from __future__ import annotations


def _node(key: str, layer: str, description: str, **evidence: object) -> dict[str, object]:
    return {
        "key": key,
        "layer": layer,
        "description": description,
        "evidence": evidence,
        "source": "goal_plan#M01 and production call sites",
    }


NODE_INVENTORY = (
    _node("core.admission", "core", "request and application admission", spans=("db.transaction.write", "workflow.import.commit")),
    _node("db.connection", "database", "connection acquisition", spans=("db.connection.connect",)),
    _node("db.begin", "database", "read or write transaction begin", sql_actions=("BEGIN", "BEGIN IMMEDIATE")),
    _node("db.identity", "database", "storage instance identity check", spans=("db.identity_verify",)),
    _node("db.query", "database", "SQL SELECT execution", sql_actions=("SELECT",)),
    _node("db.result_consume", "database", "ORM result consumption", spans=("db.sql.consume",)),
    _node("db.orm_mapping", "database", "ORM execute and scalar mapping", spans=("db.session.execute", "db.session.scalars")),
    _node("db.flush", "database", "ORM flush", spans=("db.orm_flush",)),
    _node("db.commit", "database", "transaction commit", spans=("db.commit", "db.session_commit")),
    _node("db.rollback", "database", "transaction rollback", spans=("db.session_rollback",)),
    _node("db.notify", "database", "commit notification callbacks", spans=("db.notify", "db.publish_changes")),
    _node("storage.file_identity", "storage", "stat/lstat identity checks", spans=("file.file_identity", "file.os.lstat")),
    _node("storage.probe", "storage", "content probe and validation", spans=("media.probe",)),
    _node(
        "storage.decode_pixels", "storage", "pixel decode boundary", spans=("media.read_pixels", "media.read_raster", "media.video_frames")
    ),
    _node("storage.array_convert", "storage", "contiguous/endian array conversion", spans=("media.ascontiguousarray",)),
    _node("storage.fits_encode", "storage", "FITS encoder call", spans=("media.fits_encode", "media.fits_write_hdu")),
    _node("storage.ser_write", "storage", "SER writer call", spans=("media.write_ser",)),
    _node("storage.stage", "storage", "private stage write/fsync", spans=("file.write_stage", "file.write_image_payload", "file.os.fsync")),
    _node(
        "storage.publish",
        "storage",
        "verified final publication",
        spans=("file.publish_asset_stage", "file.publish", "file.rename_directory_verified"),
    ),
    _node("workflow.preview", "workflow", "import preview and plan construction", spans=("workflow.import.preview",)),
    _node("workflow.accept", "workflow", "commit and queue admission", spans=("workflow.import.commit",)),
    _node("workflow.queue", "workflow", "formal queue wait and worker start", spans=("workflow.queue_wait", "thread.future_wait")),
    _node("workflow.convert_window", "workflow", "bounded conversion window", spans=("workflow.import.conversion_window",)),
    _node("workflow.stage_members", "workflow", "unit member staging", spans=("workflow.import.stage_members",)),
    _node("workflow.publish_image_batch", "workflow", "image batch publication", spans=("workflow.import.publish_image_batch",)),
    _node("workflow.publish_unit", "workflow", "unit publication", spans=("workflow.import.publish_unit",)),
    _node("workflow.register", "workflow", "asset and managed-file registration", sql_tables=("assets", "managed_files")),
    _node("workflow.cancel", "workflow", "operation cancellation boundary", spans=("workflow.operation.cancel",)),
    _node("workflow.retry", "workflow", "retry admission and execution", spans=("workflow.import.retry",)),
    _node("workflow.recovery", "workflow", "startup recovery", spans=("workflow.recovery.startup",)),
    _node("workflow.receipt", "workflow", "terminal receipt readback", spans=("workflow.import.receipt",)),
    _node("http.authorize", "http", "request authorization", spans=("http.authorize",)),
    _node("http.body", "http", "request body or upload read", spans=("http.body",)),
    _node("http.parse", "http", "path/query/body model parsing", spans=("http.parse",)),
    _node(
        "http.service",
        "http",
        "business service dispatch",
        spans=("service.devices.list", "service.service.list", "service.preview.preview"),
    ),
    _node("http.encode", "http", "response model encoding", spans=("http.encode",)),
    _node("http.client_receive", "http", "client receive and JSON parse", metrics=("client_receive_ms", "response_parse_ms")),
    _node("mcp.entry", "mcp", "public MCP entry execution", spans=("mcp.entry.run",)),
    _node("mcp.catalog", "mcp", "category discovery and schema projection", spans=("mcp.catalog.available", "mcp.catalog.describe")),
    _node(
        "mcp.execute",
        "mcp",
        "business operation execution",
        spans=("mcp.catalog.call", "service.devices.list", "service.service.list"),
    ),
    _node("mcp.project", "mcp", "MCP result projection", spans=("mcp.entry.run",)),
    _node("frontend.parse", "frontend", "JSON and Schema parsing", metrics=("json_ms", "parse_ms")),
    _node("frontend.state_tree", "frontend", "state derivation and tree construction", metrics=("group_ms", "tree_ms")),
    _node("frontend.component", "frontend", "component mount and interaction readiness", metrics=("mount_ms", "ready_ms")),
    _node("frontend.layout_paint", "frontend", "layout, paint and scroll readiness", metrics=("scroll_ms", "ready_ms")),
    _node("frontend.long_task", "frontend", "main-thread long tasks", metrics=("long_task_total_ms",)),
    _node("frontend.release", "frontend", "unmount and resource release", metrics=("remaining_nodes", "remount_ms")),
    _node("journey.startup", "journeys", "isolated host startup to ready", metrics=("startup_ms",)),
    _node("journey.ready", "journeys", "host status and capability readiness", metrics=("ready_ms",)),
    _node(
        "journey.request", "journeys", "cross-entry HTTP/MCP request", metrics=("project_setup_ms", "import_preview_ms", "mcp_readback_ms")
    ),
    _node("journey.task", "journeys", "background task completion", metrics=("import_wait_ms", "export_ms")),
    _node("journey.notify", "journeys", "notification and UI refresh", metrics=("notify_ms",)),
    _node("journey.close", "journeys", "shutdown and cleanup", metrics=("cleanup_ms",)),
)
