---
name: astrophoto-assets
description: Search, update, export, delete, repair and import astronomical assets in the registered local library.
---

# Asset media operations

Use these tools only for a media task the user requested. Call `media_capabilities` when support for a format is unclear.

For import parameters, request `list_category_tools` with `{"category":"assets","names":["asset_import_preview","asset_import_commit","asset_operation_get"]}` in one call.

## Asset library operations

Use the returned integer preview_id, destination and confirmation in the same connection. Where required, choose a short unique idempotency_key for each new action and keep it for reconciliation. If a preview reference is lost after submission, inspect asset_operation_list and asset_operation_get on the original library. Report unresolved outcomes without resubmitting.

For calibration material, use `asset_statistics` with `{"frame_type":["dark","flat","bias","dark_flat"],"role":["master","capture"],"group_by":"frame_type_role"}`. Open a group using `asset_search` with its frame_type and role arrays, omitting group_by. For exact matches, pass exposure_s (positive seconds per frame), gain, temperature_c or bin (positive integer) as numbers to both operations. Zero gain and negative temperatures are valid. Search also supports sorting by exposure_s, gain or temperature_c, with missing values last. Use asset_update with expected_version to reclassify the original asset, never copy it. Only single images can be masters. This view never binds or applies calibration.

Use `asset_search` with only the user's known filters. Search and statistics accept exact camera, primary_optics, equipment_setup and filters names, including inactive profiles. Supply names or IDs for each role, never both. Search defaults to 10 entries. Keep sort, direction and filters unchanged while following next_cursor. Compact results support candidate selection; use `view: "summary"` to compare capture details. A name match may be ambiguous across types. Read one selected result with `asset_get`, then retain its integer ID for writes. Use `asset_files` with the current parent version to inspect stable file IDs and positions. `asset_references` and `asset_provenance` report direct relationships only.

Use `asset_update` with the selected integer `asset_id`, its current `expected_version`, and only the intended changes. Omit fields to preserve them and pass explicit `null` only to clear nullable values. Equipment changes require the current version basis. On a conflict, reread and reconcile the user's intent. Never silently substitute a newer version.

For a sequence frame, `asset_set_frame_excluded` preserves the registered file and position while changing its exclusion status. Use the parent asset ID, file ID, current parent version and desired boolean.

## Open, export, delete, and repair

- Use `asset_resolve_files` only for explicitly authorized local file access. Supply asset_id and optionally file_id. Use the returned directory and filenames for this action only. Never infer sibling files or persist the path. If verification fails, refresh the file list and ask before repair.
- `asset_open_folder` opens the registered folder on this host when requested. Its response has no path.
- Export requires a directory the user supplied for this action. Call `asset_export_destination` with that directory, then pass its returned short-lived token to `asset_export` with the selected asset ID, current version and a new idempotency key. Export includes excluded sequence files. Use `asset_operation_get` to read the receipt. If the response is lost, use `asset_operation_lookup` with the original `kind: "export"` and key. After restart, an `unconfirmed` export requires the user to select its original output directory again; obtain a fresh destination token and call `asset_export_verify` with the original operation ID. This checks recorded output names, file identities and lengths, not byte equality. Missing evidence leaves the result unconfirmed. It never repeats the export. Never infer a destination from earlier conversation or include its path in a report.
- Before deleting an asset, call `asset_deletion_impact` with its integer ID. Present blockers and affected references. Proceed only after explicit approval for that exact impact, using the current version, confirmation and an idempotency key. Frame deletion follows `asset_frame_deletion_impact` then `asset_delete_frame`. If it is the last frame, use the whole-asset flow. Reconcile a lost response with the original key. Do not widen the selection or retry with a new key.
- Use `asset_repair` only for a missing member. Supply the user-selected source, current version, asset and file IDs and a fresh idempotency key without confirmation. Show the target and layout. A compatible file may contain different pixels. Ask the user to approve the replacement, then repeat the same request with the returned confirmation. Never choose a replacement automatically. Read the result with `asset_operation_get`; never disclose local paths.

## Import

Each image or sequence frame is a separate Zarr V3 array in height, width, channel order. Its single chunk uses lossless Blosc compression with Bitshuffle and LZ4 level 1 by default. The system.toml [zarr] section controls new encodings. Exports copy the registered .zarr directories. The library keeps pixel values without the original header, color profile or mosaic pattern. FITS keeps raw stored samples: standard integer encodings are preserved, while other BSCALE/BZERO scaling and BLANK semantics are not applied or retained. TIFF float16 is widened to float32. Palette TIFF is expanded to uint16 RGB or RGBA; 16-bit color PNG keeps its uint16 channels. RAW uses the active sensor area without demosaicing. Keep source files if their metadata is needed. Check the final receipt for camera and bit-depth failures. Existing library copies reuse the registered image bytes. Only the primary FITS image, the first TIFF page or the first animation frame is imported. Additional images, extensions and frames are omitted. Explain these limits before importing multi-image containers. If they conflict with the requested selection, stop and ask.

Call `asset_import_preview` with flat arguments such as `{"media_type":"image","paths":["D:/Photos/M31.fit"]}`. Use one source only. Do not send the HTTP source wrapper. For local files the preview filters extensions and preserves selection or enumeration order. Review the planned count, selected bytes and ignored names. Use `asset_import_plan` to page the manifest. Individual actions marked `checking` defer decoding to the worker. Only submit a plan whose overall state is `ready` and whose `allowed` flag is true. If the request is inspection only, stop after preview.

When the plan matches the user's request, call `asset_import_commit` with its `preview_id`. On a timeout, look up the same `preview_id`; do not create a replacement plan or repeat the source selection. If the name conflicts, ask the user to approve the suggested name before updating the plan. Read the operation by ID and report created, failed, and remaining units from the returned receipt. Preparation progress is not a commit. One invalid frame prevents publication of its entire sequence. Independent images can succeed separately.

## Operation recovery

Use `asset_operation_list` to find work, `asset_operation_get` to read one operation, and `asset_operation_lookup` to resolve an uncertain submission by kind and idempotency key. The workbench and MCP share the task list. Only cancel or retry jobs owned by MCP. After `asset_operation_cancel`, read the operation again to confirm its final state. Cancellation does not remove assets already created.

Use `asset_import_retry` only for reported retryable units. Unchanged originals can retry together. For a different source, preview one failed unit with `retry_for: {"operation_id": 7, "unit_index": 2}` using the actual receipt IDs. Preserve the original action and append target/version. Show the proposed files and order, then obtain explicit user approval. Pass that preview_id to `asset_import_retry` with the original operation_id, the single unit index, and a new retry key. Never submit a replacement plan as a new import. A changed candidate needs a new preview and confirmation.

Never infer missing metadata, silently narrow a source list, retry an uncertain write automatically, or treat an absent lookup result as permission to repeat the action.

Do not include source or destination paths in result summaries. Return the operation status, registered asset IDs and verified counts needed to answer the user's request.
