---
name: astrophoto-management
description: Manage the local AstroPhoto library, equipment and optical trains, and project folders and asset references. Use for importing, finding, organizing, updating, or removing AstroPhoto records and for managing calibration links.
---

# AstroPhoto management

Use the AstroPhoto MCP tools for operations on the current ComfyUI host. Call `usage_guide` first, then `list_tool_categories`, then `list_category_tools` for the relevant category. Invoke a discovered business tool using `call_tool` with its name and arguments; references below name those business tools.

Resolve records using the names returned by search tools. Use the exact returned name for subsequent operations. When a list has more results, continue with its `continue_with` identifier and required target only; omit filters and limit because the saved query is restored. Keep continuation identifiers private. They resume only the original query. Repeat the search after expiry. Ask which record or action the user means when the request is ambiguous. For updates, send only the fields the user intends to change. Use null only for fields the tool schema allows clearing.

## Library and calibration

- Use `library_list` to find assets and `library_get` to read details. Use `library_list_subframes` for individual files in a collection.
- For imports, use `library_import` with absolute paths on the ComfyUI host. Use `library_inspect_folder` if you need to see a specified folder's eligible files. Import multiple subframes as one collection. Videos, image results, and master frames each take a single file. Use `library_add_subframes` to append to an existing collection.
- Import and append return the full operation UUID in both `task` and `operation_id`. Pass that UUID to `library_import_status`. Display the short task number and actual counts. If submission is uncertain, query the original operation. If the response was lost and you have no UUID, ask the user to check the task panel and actual files. Never automatically resubmit.
- Use `library_find_calibration` to compare master frames for a collection. Explain meaningful mismatches or unknown values when choosing a master. Use `library_bind_calibration` or `library_unbind_calibration`, then read the collection to verify the resulting bindings.
- Light and Flat need a group with a camera. Dark, Dark Flat and Bias need only a camera. On collection import pass optional `master_names`. Match Flat by capture group and other applicable masters by camera. Other capture differences are advisory. Repair a failed association separately.
- Use `library_update` for metadata changes. If the result is a preview, review all affected groups by passing only the original name and `continue_with` until the last page returns a confirmation. Repeat the exact change with its confirmation and confirmed=true only after explicit approval. Use `library_remove` to delete an asset or collection, and `library_remove_subframe` to delete one member. Both remove the managed copy and preserve external originals.
- Check `library_deletion_impact` first. If there are project, calibration, or source associations, present them to the user and supply the returned `confirmation` with `confirmed: true` only after explicit approval. For a subframe use its registered path or exact file name unique within the collection. The identifier is not proof of user approval. If the confirmation expires or the impact changes, inspect it again and ask again. File protection remains independent. Keep confirmation identifiers private. Use them only for the inspected target and impact.

## Equipment and optical trains

Discover device and group tools in the `equipment` category.

- Use `equipment_list` and `equipment_get` to find devices, and `equipment_group_list` and `equipment_group_get` for groups.
- Use `equipment_create` to register equipment and `equipment_group_create` to assemble a group using exact equipment names.
- Edit equipment with `equipment_update` or `equipment_group_update`. To replace a used group's camera, primary optics or accessory, create a separately named group. Check both names after an unconfirmed rename before retrying.
- Use `equipment_delete` or `equipment_group_delete` for explicit deletion requests. Device deletion detaches live references while preserving historical snapshots. Deleted groups disappear from new binding choices; existing assets retain historical equipment information.

## Projects

- Use `project_list` and `project_get` to locate the project and destination. Project paths are logical paths such as `/Raw/Lights`; they represent folders within the project. Use `project_create`, `project_update`, and `project_create_folders` to manage project structure.
- Resolve each asset in the library before calling `project_add_assets` with the project name, folder path, and asset names. Use `project_update_node` to rename or move a node.
- Use `project_remove_node` for a folder or reference and `project_delete` for the whole project. Both require the `confirmation` handle from `project_impact` and explicit user approval; a removal without the handle is refused. Project deletion removes project structure and references while preserving the library records and disk files. Use `project_impact` when the user asks what a removal would affect.

Read back the relevant asset, device, group, or project after a change. For removals, verify absence in the corresponding list or lookup. Report the target and what the tool confirmed, including any unresolved or partial outcomes.

## Online workflow drafts

Discover workflow tools and choose an active canvas_id from workflow_canvases. Inspect the draft before editing. Use node_describe for constraints and node_inspect for writable instance values. Apply node_update for parameters or workflow_patch for graph edits. Save explicitly. On unconfirmed edits use canvas_command_status with the original command_id and check the draft before any further write.

Use node_preview to establish a baseline on a computed output. After tuning, node_compare returns best then current with the same display curve. Keep the frame_id and both version IDs for node_decide. Finish with the names you tuned and a command_id. Verify finished before reporting a restore. Run only on explicit request using the active canvas_id, revision and a new request_id. Recover an uncertain submission with workflow_status(request_id), never by resubmitting.
