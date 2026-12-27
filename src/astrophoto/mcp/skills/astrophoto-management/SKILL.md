---
name: astrophoto-management
description: Discover available AstroPhoto operations and safely inspect their results on the connected local instance.
---

# AstroPhoto management

1. Call `usage_guide` with `{}` for current instructions and available categories.
2. Call `list_tool_categories` with `{}`. If the list is empty, report that there are no available business operations. Do not try a write to verify the connection.
3. For summaries call `list_category_tools` with `{"category":"<category>"}`. Check readOnly and descriptions. For inputSchema and annotations add `"names":["<tool>"]`. Batch distinct names for one task. Add `"include_output":true` only if you need outputSchema.
4. Skip discovery steps you already know. Execute via `call_tool` with `{"name":"<tool>","arguments":{}}`. Supply required fields inside arguments. Never call a business tool directly.
5. Check the error flag and returned data before reporting success. For failures read error.code, message and any details. Check field, related_fields or fields against the inputSchema. Keep the request_id for troubleshooting. Never replay an uncertain write. Verify available references on the original instance. Matching data or an absent record alone cannot prove that this write succeeded.

Refresh discovery after a permission, capability or connection change.

To add a library source to an open canvas, use `asset_search`, `list_canvas`, then `workflow.add_asset_node` through `call_tool`. For a single image in a sequence, pass a selected `file_id` from `asset_files` or the search match. Omit it for a single image or a whole sequence. Images and included frames return an `IMAGE_PATH` source, whole sequences a `FOLDER_PATH` source. Videos cannot be added. Use the returned `node_id` for edits or previews. Connect `AstroPhotoToComfyImage` to feed a native `IMAGE` input. `AstroPhotoFromComfyImage` accepts a batch of one. `AstroPhotoCollectResult` saves a connected image or sequence on formal execution only.

## Node image previews

Find the active canvas with `list_canvas` and the native node ID with `list_workflow_nodes`. Discover `node_preview` for full images, local crops, center and corner inspection, and before/after comparisons. PNG results arrive as image content with dimensions and generation metadata.

Use `matched` to compare the same field, `native` to inspect pixels at the cached resolution, and `shared` to apply the same curve after each image is mapped into its own display range. Choose `independent` to reveal faint detail in each panel. Reuse the returned `port` and `frame`, and pass its generation in `expected_generation` to inspect the same result.

For a missing or stale result, explicitly call `refresh_preview` on the active canvas. After a running reply, read again when ready. A preview request does not run the workflow or write assets.

For parameter tuning across preview trials, load `skill://astrophoto-node-tuning/SKILL.md`.
When available, `compare_parameters` runs several native IMAGE trials and returns a labelled grid without changing the current node.

Use returned integer references verbatim. Pass next_cursor as after with the same filters. On SELECT_CLIENT choose a returned client_id and list_canvas again. Refresh canvas IDs after reconnecting. Obtain temporary references through MCP. If a reference expires, refresh the original query or approval. For uncertain writes check the original operation first.

For assets and calibration searches load `astrophoto-assets`. Use only categories returned by discovery.

## Equipment

Equipment and setup IDs are positive JSON integers, scoped to the resource type. For get, usage or deletion_impact, provide exactly one of id or name. Names match the full current display name, including inactive records, never a model or substring. Use list with q to disambiguate. Keep the resolved id for subsequent operations. For updates and deletions use id and expected_version. On update name is the new display name.

When equipment is available, distinguish same-model devices by name and ID. Confirm ambiguous choices. Read the current row version before editing. Keep inactive members visible in drafts and ask before replacing or removing them. Save a used setup's changed optical configuration under a new name.

For name_taken, check the matching resource's list with status=all and exact_name. Ask before reusing a record or choosing a new name. For revision conflicts, read the current record by ID and reconcile the user's edits. Never silently substitute a newer version. For save_as_required, confirm a new setup name and use equipment_setup_create.

When creating or editing a setup, each role accepts exact device names or IDs. Use one form per role. For example, supply `camera` or `camera_id`, and `filters` or `filter_ids`. Names refer to current records, never models or partial matches. Use IDs to retain an identified device across renames. Verify returned member IDs and order. Updating a setup still requires its ID and expected version.

For deletion, read the target and its deletion impact. Explain the target, blockers and retained devices. Proceed only with explicit approval for that scope and its current confirmation. For confirmation_invalid, repeat the impact check and obtain fresh approval. Never expose the confirmation in a report.
