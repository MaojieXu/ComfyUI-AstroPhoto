"""Discover and edit open ComfyUI workflows without saving or executing them."""

from functools import partial
from typing import TYPE_CHECKING

from ...schemas import workflow as w
from ...schemas.common import InputModel
from ..discovery import Operation

if TYPE_CHECKING:
    from ...app import Application

CATEGORY = "workflow"
DESCRIPTION = "Inspect and edit live ComfyUI tabs. Start with list_canvas. No save or execution."


def operations[T](app: "Application[T]") -> list[Operation[InputModel]]:
    bridge = app.workflow
    if bridge is None:
        return []

    def available() -> bool:
        return app.runtime.trusted_local and not app.stopping

    def op(name: str, model: type[InputModel], description: str, *, read: bool = False) -> Operation[InputModel]:
        return Operation(
            name=name,
            category=CATEGORY,
            parameters=model,
            description=description,
            output=w.Result,
            execute=partial(bridge.call, name),
            read_only=read,
            visible=available,
            allowed=available,
        )

    return [
        op("list_canvas", w.Page, "List open tabs by short canvas_id. On SELECT_CLIENT retry with a returned integer client_id.", read=True),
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
