---
name: astrophoto-assets
description: Search, update, export, delete, repair and import astronomical assets in the registered local library.
---

# Asset media operations

Use these tools only for a media task the user requested. Call `media_capabilities` when support for a format is unclear.

## Asset library operations

Use `asset_search` with only the user's known filters. Search and statistics accept exact camera, primary_optics, equipment_setup and filters names, including inactive profiles. Supply names or IDs for each role, never both. Search defaults to 10 entries. Keep sort, direction and filters unchanged while following next_cursor. Compact results support candidate selection; use `view: "summary"` to compare capture details. A name match may be ambiguous across types. Read one selected result with `asset_get`, then retain its integer ID for writes. Use `asset_files` with the current parent version to inspect stable file IDs and positions. `asset_references` and `asset_provenance` report direct relationships only.

Use `asset_update` with the selected integer `asset_id`, its current `expected_version`, and only the intended changes. Omit fields to preserve them and pass explicit `null` only to clear nullable values. Equipment changes require the current version basis. On a conflict, reread and reconcile the user's intent. Never silently substitute a newer version.

For a sequence frame, `asset_set_frame_excluded` preserves the registered file and position while changing its exclusion status. Use the parent asset ID, file ID, current parent version and desired boolean.

## Open, export, delete, and repair

- Use `asset_resolve_files` only for explicitly authorized local file access. Supply asset_id and optionally file_id. Use the returned directory and filenames for this action only. Never infer sibling files or persist the path. If verification fails, refresh the file list and ask before repair.
- `asset_open_folder` opens the registered folder on this host when requested. Its response has no path.
- Export requires a directory the user supplied for this action. Call `asset_export_destination` with that directory, then pass its returned short-lived token to `asset_export` with the selected asset ID, current version and a new idempotency key. Export includes excluded sequence files. Use `asset_operation_get` to read the receipt. If the response is lost, use `asset_operation_lookup` with the original `kind: "export"` and key. After restart, an `unconfirmed` export requires the user to select its original output directory again; obtain a fresh destination token and call `asset_export_verify` with the original operation ID. This reads and verifies the original output only. It never repeats the export. Never infer a destination from earlier conversation or include its path in a report.
- Before deleting an asset, call `asset_deletion_impact` with its integer ID. Present blockers and affected references. Proceed only after explicit approval for that exact impact, using the current version, confirmation and an idempotency key. Frame deletion follows `asset_frame_deletion_impact` then `asset_delete_frame`. If it is the last frame, use the whole-asset flow. Reconcile a lost response with the original key. Do not widen the selection or retry with a new key.
- `asset_repair` accepts one backup path explicitly supplied by the user for a file confirmed missing. Do not search folders or choose a similarly named file. It queues repair. Read the outcome with `asset_operation_get` and omit the source path from summaries.

## Import

Call `asset_import_preview` with a `MediaImportInput` describing one media type and one source. Review the returned state, allowed flag, blockers, item order, conversions, and planned asset count. Do not commit a blocked or checking plan. If the user asked only to inspect, stop after preview.

When the plan matches the user's request, call `asset_import_commit` with its `preview_id`. On a timeout, look up the same `preview_id`; do not create a replacement plan or repeat the source selection. Read the operation by ID and report created, failed, and remaining units from the returned receipt.

## Operation recovery

Use `asset_operation_list` to find work, `asset_operation_get` to read one operation, and `asset_operation_lookup` to resolve an uncertain submission by kind and idempotency key. `asset_operation_cancel` requests cancellation; read the operation again to confirm its final state. Cancellation does not remove assets already created.

Use `asset_import_retry` only for the operation's reported retryable units. Use retryable_units from the receipt. For an append, preserve the original asset_id and expected_version in append_to. Never retry as a new sequence or change targets. A blocked preview cannot authorize a retry. Keep the original operation ID, supply a fresh idempotency key for this retry action, and provide a newly checked preview only when the source must be selected again.

Never infer missing metadata, silently narrow a source list, retry an uncertain write automatically, or treat an absent lookup result as permission to repeat the action.

Do not include source or destination paths in result summaries. Return the operation status, registered asset IDs and verified counts needed to answer the user's request.
