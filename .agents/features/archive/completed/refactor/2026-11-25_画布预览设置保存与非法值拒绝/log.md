# 画布预览设置保存与非法值拒绝

## 当前状态

- 状态：已完成（completed／refactor）。预览设置的 canvas 字段可保存、回读并参与修订冲突检测，非法值被拒绝。
- 目标：设置契约中校验的字段确实生效，不再出现「校验通过但后端丢弃」的半实现配置。
- 剩余工作：无。
- 待决定事项：无。

## 当前需求

- R1（已确认，来源 2026-11-25-06-v1-legacy-remediation 的 F-chat1-017）：`PUT /previews/settings` 的 canvas 必须传入并持久化，`GET` 返回保存值，非法 canvas 拒绝。
- R2（已确认，FR-chat1-002 AC-02）：逐接口契约与实现一致，不保留无行为字段。

## 方案与决策

- `set_preview_settings` 把 canvas 传入更新，`canvas_preview` 读取并校验 settings 中的 canvas，加载时校验已存值。
- 修订号语义保留：同 expected_revision 重复提交返回 409，非法尺寸返回 422。
- 前端设置页可以选择不提供 canvas 编辑控件，但契约字段必须真实生效；本条按接口契约验收，不要求新增界面控件。

## 验收场景

### S1：canvas 保存、回读与修订冲突

- 前置条件：宿主应用在隔离数据根启动，可信本机来源。
- 操作与输入：运行 `tests/integration/test_siril_api.py::test_generic_scientific_nodes_and_routes_without_siril`。
- 预期结果：PUT canvas 200 且 revision 递增；GET 返回相同 canvas；同 revision 重复提交 409；width=1 返回 422。
- 当前验证：本轮实际运行，1 passed。未覆盖项：前端设置页的视觉呈现与 CSS 变量应用。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -v tests/integration/test_siril_api.py -p no:cacheprovider` 退出码 0，3 passed / 1 skipped，本用例 PASSED；断言 PUT canvas 200 且 revision 递增、GET 返回相同 canvas、同 revision 重复提交 409、width=1 返回 422。实现现位于 `astrophoto/workflow/preview/settings.py:17`（传 `preview_canvas`）与 `astrophoto/storage/runtime.py:294-305`（`validate_canvas_preview` 后写入 `settings["preview"]["canvas"]`），`astrophoto/core/config.py:89` 的 `canvas_preview` 读取该字段。原文 影响文件 里的 `astrophoto/api/scientific.py` 与 `frontend/src/api/previewSettings.ts` 已不存在（前者迁到 `astrophoto/workflow/preview/`，后者随前端接口目录调整移除），属历史路径。未覆盖项不变。

## 影响文件

- 2026-11-25｜修改｜`astrophoto/api/scientific.py`、`astrophoto/core/config.py`、`frontend/src/api/previewSettings.ts`、`tests/integration/test_siril_api.py`、`frontend/tests/components/StorageSettings.test.ts`、`docs/domains/siril.md`｜canvas 持久化与校验。
- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-11-25_画布预览设置保存与非法值拒绝/log.md`｜承接 F-chat1-017 与 TC-chat1-006。

## 关键变化

- 2026-11-25：审计发现 canvas 被校验但未传下游，同日补齐持久化。
- 2026-12-06：拆出本场景，判定 completed 依据是本轮接口用例通过。
