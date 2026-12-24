"""Discover and edit open ComfyUI workflows without saving or executing them."""

from collections.abc import Callable
from functools import partial
from typing import TYPE_CHECKING, Any, cast

from ...schemas import workflow as w
from ...schemas.common import InputModel
from ...services.nodes.resources import resolve_asset_node_source
from ..discovery import Operation

if TYPE_CHECKING:
    from ...app import Application
    from ...services import LibraryServiceRegistry

CATEGORY = "workflow"
DESCRIPTION = "Inspect and edit live ComfyUI tabs. Start with list_canvas. No save or execution."


def operations(app: "Application[LibraryServiceRegistry]") -> list[Operation[Any]]:
    bridge = app.workflow
    if bridge is None:
        return []

    def available() -> bool:
        return app.runtime.trusted_local and not app.stopping

    def add_asset_node(data: w.AddAsset) -> w.Result:
        with app.storage.acquire_library_service_binding() as binding:
            source = resolve_asset_node_source(
                cast("LibraryServiceRegistry", binding.active_library_services).library_media_runtime,
                data.asset_id,
                data.file_id,
            )
            added = bridge.dispatch_workflow_request(
                "add_node",
                w.Add(
                    canvas_id=data.canvas_id,
                    client_id=data.client_id,
                    type=source.registered_node_type,
                    title=source.source_display_title,
                    position=data.position,
                    parameters={"source": source.source_input_locator},
                ),
            )
        if not added.ok:
            return added
        node_id = added.data.get("node_id")
        if type(node_id) is not int:
            return w.Result(ok=False, error="RESULT_UNCONFIRMED")
        result = w.Result(
            ok=True,
            data={
                "node_id": node_id,
                "node_type": source.registered_node_type,
                "title": source.source_display_title,
                "asset_id": data.asset_id,
            },
        )
        if data.file_id is not None:
            result.data["file_id"] = data.file_id
        return result

    def op[P: InputModel](
        name: str, model: type[P], description: str, *, read: bool = False, execute: Callable[[P], w.Result] | None = None
    ) -> Operation[P]:
        return Operation(
            name=name,
            category=CATEGORY,
            parameters=model,
            description=description,
            output=w.Result,
            execute=execute or partial(bridge.dispatch_workflow_request, name),
            read_only=read,
            visible=available,
            allowed=available,
        )

    return [
        op(
            "list_canvas", w.Page, "List open tabs by short canvas_id. On SELECT_CLIENT retry with a returned integer client_id.", read=True
        ),
        op("get_workflow", w.Canvas, "Read the official workflow JSON including unsaved edits.", read=True),
        op("create_workflow", w.Create, "Open a new temporary workflow, optionally from official JSON."),
        op("activate_workflow", w.Canvas, "Show a tab by canvas_id."),
        op("update_workflow", w.Update, "Rename a temporary tab OR replace the graph with official JSON."),
        op("close_workflow", w.Close, "Close a tab. Confirm discard_changes for unsaved work. Never deletes a file."),
        op("list_node", w.Types, "Search registered node types, paged. Returns total matches.", read=True),
        op("get_node_definition", w.Definition, "Inspect ports and named widgets before adding a node.", read=True),
        op("list_workflow_nodes", w.Canvas, "List root graph instances and native IDs.", read=True),
        op("get_node", w.Node, "Read a node by native ID and its serialized widgets.", read=True),
        op("add_node", w.Add, "Activate the tab and add a registered node. Supply parameters by widget name."),
        op(
            "add_asset_node",
            w.AddAsset,
            "Add a library asset to an open canvas by asset_id. For one sequence image, pass file_id from asset_files or a search match.",
            execute=add_asset_node,
        ),
        op("update_node", w.Change, "Activate and change only specified title, position, size or named widgets."),
        op("delete_node", w.Node, "Remove a node and attached links from the target graph."),
        op("list_links", w.Canvas, "Read official root graph links.", read=True),
        op("connect_nodes", w.Connect, "Connect zero-based slots on two nodes. Disconnect occupied inputs first."),
        op("disconnect_nodes", w.Disconnect, "Remove the given native link."),
        op("edit_workflow", w.Batch, "Edit in order. Use prior ref or ID in endpoints. Stops on error, retains completed edits."),
        op("undo", w.Canvas, "Undo the last host edit."),
        op("redo", w.Canvas, "Redo the last host edit."),
        op("fit_view", w.Canvas, "Fit graph nodes in the viewport."),
    ]
