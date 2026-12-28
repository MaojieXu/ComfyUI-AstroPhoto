---
name: astrophoto-workflow-building
description: Build, edit, save and track explicitly authorized ComfyUI workflows using AstroPhoto MCP.
---

# Build a workflow

Discover workflow operations through list_category_tools and invoke them through call_tool. Keep canvas edits, file saves, formal execution and library writes as separate permissions.

1. Use list_canvas with include_nodes when helpful. Resolve SELECT_CLIENT using the user's page. Keep client_id, canvas_id and version together. Never identify a tab by title alone. If two targets remain plausible, ask. For a new workflow use create_workflow. To protect an original, use save_workflow_as and verify activation before editing the copy. Check autosave and automatic queue settings.
2. Discover node types with list_node, then get_node_definition with types for the shortlist. Use real slot indexes, parameter IDs, bounds and declared types. Use astrophoto-assets for asset_id and optional file_id. Arrange sources on the left and outputs on the right, avoiding existing nodes.
3. Pass expected_version and require_active for active-tab changes. Prefer one edit_workflow with ordered operations. Example source operation: {"op":"add_asset_node","ref":"red","asset_id":12}. Later operations can use that ref, e.g. {"op":"connect","from":["red",0],"to":[7,0]}. Verify both slots first. Use a sequence source only when the whole sequence is wanted.
4. For a rectangle pass {"x":10,"y":20,"width":128,"height":96}, for points use [[10,20],[30,40]], for regions use an array of rectangles. For a selection use get_node with include_members on the active tab. Pass member_generation from members[field].generation and exact returned names in the intended order. Separate source rewiring from selection. Do not change library exclusions. If any operation fails, inspect completed and failed_index, reread the graph and repair only missing changes. On stale or unknown responses never replay the batch.
5. Delegate optional tuning to astrophoto-node-tuning using this exact page, canvas, node and goal. Read the updated version before saving. Use save_workflow or save_workflow_as only as requested. Confirm destination and overwrite permission. Report what is saved and what remains unsaved.

## Run only on explicit request

Read back the active root and outputs, including side effects. Submit run_workflow with the current expected_version and a unique idempotency_key for this intent. Set allow_library_write only for authorized library publication. Keep the original key even if the reply is lost. Use get_workflow_job with job_id or the original key. On unconfirmed status, reconcile, never resubmit under another key. Use cancel_workflow_job only for the selected job and check the final status. Report execution, observed outputs and confirmed asset IDs separately. A cancellation request does not prove termination or undo written files.
