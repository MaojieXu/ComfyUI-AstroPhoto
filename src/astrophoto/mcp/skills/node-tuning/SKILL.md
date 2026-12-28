---
name: astrophoto-node-tuning
description: Tune AstroPhoto workflow node parameters with controlled preview trials and visual or measurable comparisons over MCP.
---

# AstroPhoto node tuning

Use this skill when a user asks to tune an existing node, improve a result, or compare parameter settings. One trial is one parameter set with a confirmed result. A tool accepting new settings does not count as a trial.

## 1. Find the target and define success

1. Use `list_canvas`, `list_workflow_nodes`, and `get_node` to identify the page, canvas, node, and current values. If several live pages remain plausible, resolve the target with the user before writing. Keep the original values of any controls you will change.
2. Use `get_node_definition` to check inputs, outputs, control names, types and available limits. Use only options, bounds and steps you can verify. When the schema has no usable range, explore close to the current value or documented default.
3. Turn the user's objective into one observable goal and one or two things to preserve. For example, make a faint object easier to see while keeping the background and bright cores under control. Check the input connection if the output is blank or the node has no usable result.

## 2. Establish a comparable baseline

- Request the existing result with `get_preview`. For image-processing parameters, start with `stretch: "none"` so the display curve doesn't hide differences between trials. If the user wants a particular display stretch, keep it fixed and record it. `compare_preview` defaults to independent curves. Set `stretch_scope: "shared"` to compare brightness with the before panel's curve.
- Use the whole frame for overall brightness, framing or artifacts. Pick one or two diagnostic crops using `crop_preview`, for example a faint structure and a bright or noisy area. Fix the output port, frame, display mode, crop center, and crop size across trials. Use `native` to inspect cached pixels and `matched` when comparing the same field at a common scale. When geometry changes, compare equivalent subjects or overlap, and report any alignment limits.
- For an input, follow get_node's live source slot to the upstream output and verify its port and frame. Use inspect_preview with regions such as [{"center":[0.45,0.55],"size":[256,256]}]. Coordinates are normalized and sizes are source pixels. Check actual bounds. Never insert a Crop node to inspect pixels.

## 3. Compare without changing the graph

Use compare_parameters on a supported published result. Keep client_id, canvas_id, node_id, port, frame and expected_generation fixed. Verify the participating inputs, especially each channel of a composite. Reject stale evidence after changes. Use the real controls from get_node_definition.

- Start with two to four small changes around the baseline. For Siril Auto Stretch, try variants [{"targetbg":0.2},{"targetbg":0.3}] only if those values suit the goal. Each patch is relative to the original. Use search only for supported controls.
- Use stretch_scope "shared" and display_reference "current" for a fixed baseline curve, or stretch "none". Independent stretching only supports structural inspection. Include one faint feature and one bright or noisy region. Request statistics only when they help a decision.
- Reinspect finalists with comparison_id and candidate_ids and optional new regions. Check reused and original_candidate_ids. A fresh comparison can renumber candidates. regions_only limits the view, and only a declared local policy permits local computation. Review the full frame before adoption.
- Ignore failed panels. If the result is inconclusive, retain the baseline. Stop on a clear gain without damage, repeated negligible gains, missing evidence or the agreed budget. A recommendation does not authorize edits. Unsupported trials do not authorize live experimentation.

## 4. Apply only when authorized

Report the best observed choice with its exact values, visual evidence and trade-offs. Inspect sky noise and bright cores for stretch, color casts and star halos for composites. If approved, call update_node once with the unchanged expected_version, comparison_id and candidate_id. Do not mix in other fields. Request preview when needed. On a stale result re-establish the baseline. On uncertain write or failed refresh use get_node before retrying anything. Confirm the actual values and new generation. Saving, running and publishing require separate permission.
