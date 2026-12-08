# Pi 报告失败项回查记录

2026-12-06 按仓库内 Feature、archive、docs、tests 和当前工作树检索。原始完整清单没有进入仓库：34 项 P1/P2/P3 审查项和 20 项非宿主集成失败的具体测试名仅存在于仓库外的 Pi 会话记录（`...2026-12-05T23-46-46-076Z_01a2489a....jsonl`）。仓库只有摘要，因此不能声称本文件是穷尽所有 Pi 会话的唯一清单。

## 可核实结果

- 20 项非宿主集成失败（设备 7、MCP 素材 8、素材删除 5）有 archive 摘要；本轮重跑 `tests/integration/test_library_mcp.py tests/integration/test_unified_asset_removal.py tests/integration/test_equipment_api.py` 为 40 passed，完整非 host 集成为 310 passed。
- 34 项原报告称 34/34 已处理；其中 P2-5（`master_type` 缺省导致列表失败）仍缺可复现证据，当前代码在 `astrophoto/assets/library/service.py` 对 master frame 缺省补 `unknown`，但没有把该 Pi 报告原始场景重新固化。
- P2-6/P2-8/P2-9/P2-18 需要真实宿主界面预览；P2-20 真实子图执行、P2-21/P2-22 真实 Siril 命令/预览仍需单独验证。P2-9 旧报告的 8 秒成功通知已被本次用户确认的 4 秒成功矩阵取代，不是回归。
- sidecar 测试不稳定与 Pi 20 项集成失败不是同一问题；它是恢复发布期间的外部 SQLite 辅助文件检测缺口。`astrophoto/storage/recovery.py` 已增加扫描后 sidecar 路径核对，保留 `RECOVERY_REQUIRED` 和 guard；现有用例连续 6 次通过，完整恢复文件 33 passed。
- 旧 archive 中“sidecar 未通过/未归因”的记录是修复前证据，不能作为当前行为；当前结论以本 Feature 的 TEST 和实际运行为准。

## 仍需

- 若用户能提供 Pi 会话的完整清单，可逐项建立可复跑命令和状态表。
- 未重新验证的 P2-5、真实宿主界面、真实子图、真实 Siril 不应标记为通过。
