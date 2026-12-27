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
- Trials use each input's full pixel grid. Keep trials separate from formal runs and library imports. Inspect the current generation before requesting a refresh. The isolated native IMAGE demo returns 8-bit PNG panels. File-backed nodes return 16-bit PNG panels. Either panel can be smaller than its source. Display changes never modify the underlying calculation. Report the observed region and image size, use native crops for pixel detail, and compare matched panels only when sizes and placements agree. If the observable output is a metric, list or count, compare that directly. If MCP cannot return the evidence needed to judge it, report the limit and keep the judgment provisional.

## 3. Run short, controlled trials

Use `compare_parameters` for supported single-input frame nodes such as Siril Auto Stretch and the native IMAGE demo. First read `get_node` and ensure the node has a current result. Pass `canvas_id`, `node_id`, the observed `port`, `frame`, `expected_generation` and `variants` such as `[{"targetbg":0.15},{"targetbg":0.35,"linked":false}]`. Each candidate inherits the other current controls and starts from the same original input. The PNG shows the input, current output and numbered trials. Read `data.panels` for complete parameters. Apply only an approved choice with `update_node`. If stale, refresh and read the new generation first. On PREVIEW_UNSUPPORTED report the limitation before using any live edits.

For three rounds of ten Auto Stretch candidates, replace `variants` with `search: {}`. Keep stretch at none and pin the returned generation for both follow-ups. Rank two distinct labels best first, e.g. `search: {"leaders":[1,2]}` from #1–10. Keep those leaders and add `"finalists":[16,12]` chosen from #1–20 for the last ten. Compare all rounds before recommending. Restart the ranking if the baseline changes.

Current starts with the canvas output. In later rounds Current (#N) shows the first ranked choice from leaders, then finalists. It is recomputed from the original input alongside ten new candidates. Keep the canvas unchanged between rounds.

1. Change one meaningful parameter first. Compare a conservative and a stronger setting around the baseline. Then refine near the best observed setting. Hold the other controls fixed, or state which coupled controls you had to move together. Snap values to valid steps and skip duplicate settings.
2. Write with `update_node` using named parameters and the canvas `expected_version`. For the current tab pass `require_active: true`. Optionally include `preview` to request the output in the same call. A `running` reply means the trial is pending: pass its `request_id`, canvas, node, port and frame to `get_preview` within a bounded retry window. A failed preview does not undo the edit. After a change, check that the preview is current before scoring it. Use its returned `generation` as `expected_generation` for linked crops or inspections.
3. Record the changed values, generation or other evidence, what improved, and what got worse. Use the user's requested trial count. If they gave no count, three distinct settings plus the baseline are a useful starting point when trials are cheap. Stop when the objective is met, results stop improving, the available budget runs out, or a failure blocks comparable evidence.
4. If an edit result is uncertain, read the node on the original canvas before proceeding. Keep failed or stale renders out of the rankings. Tune on previews unless the user requests formal execution.

## 4. Pick and verify

Keep the candidate that best meets the stated goal while preserving the requested qualities. Compare the evidence for both gain and trade-off. If no candidate improves on the baseline, restore the original values. If the best candidate is from an earlier trial, reapply it, read back the node, and refresh the chosen preview. Report the best **among the settings tested**, with the tried values and a concrete visual or measured reason.

| Node goal | Inspect across trials |
| --- | --- |
| Reveal faint detail | Faint structure, background grain, the transition out of bright cores |
| Reduce noise | Smooth background, faint structures and star edges in the same crop |
| Sharpen | The same star and detail edge, especially halos, ringing, and amplified noise |
| Register or stack | Matching stars and overlap, edge artifacts, and any available quality or rejection metrics |
| Crop or mask | The boundary and the subject kept inside it, plus the full output framing |

Use AstroPhoto MCP for all tool actions when requested. Find operation schemas through `list_category_tools` and invoke them through `call_tool`. For an image trial a comparable read request looks like `{"name":"crop_preview","arguments":{"canvas_id":12,"node_id":4,"port":"result","frame":0,"expected_generation":7,"center":[0.77,0.51],"size":[256,256],"scale":"native","stretch":"none"}}`. Replace all identifiers and coordinates with those from the current task.
