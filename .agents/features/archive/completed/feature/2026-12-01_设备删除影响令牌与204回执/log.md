# 设备删除影响令牌与 204 回执

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：删除设备必须先取影响回执并回传令牌，成功后返回 204 空响应体与规范的 `X-Request-ID`。
- 当前进度：路由声明、服务校验与用例齐备，本轮通过。
- 剩余工作与待决定：无。范围外：删除时如何处置仍存在的引用见 `2026-11-22_删除被引用设备前的影响确认与引用解除`（待决定）。

## 当前需求

- R1（已确认，`docs/api/http/contracts.md:67`）：`DELETE /equipment/{id}` 需要 `deletion-impact` 返回的令牌，缺失或失配即拒绝。
- R2（已确认，现行契约）：成功删除返回 204 且响应体为空，`X-Request-ID` 是规范 UUID，便于跨端核对同一次请求。

## 方案与决策

- 路由声明把状态码与请求体写在声明里：`RouteSpec("DELETE", "/equipment/{id}", remove, 204, body_model=DeleteConfirmation)`（`astrophoto/equipment/devices/routes.py:90`）；影响回执为 `GET /equipment/{id}/deletion-impact`（同文件 `:76`）。
- 令牌校验在写事务内：`delete_equipment` 先 `impact.verify(impact.device(session, device), token)`，再解除组合成员、素材属性与校准关联并物理删除（`astrophoto/equipment/devices/service.py:52-60`）。
- 空响应体是协议约定的一部分：204 不写 JSON，客户端按状态码判断成功，避免出现「有 body 的 204」这种实现差异。

## 验收场景

### S1：先取令牌再删除，回执 204 与规范请求 ID（关联 R1、R2）

- 前置条件：aiohttp 测试服务器与临时 SQLite，已创建一台设备。
- 操作与输入：请求 `GET /equipment/{id}/deletion-impact` 取令牌，带 `token` 提交 `DELETE /equipment/{id}`；再用缺令牌或篡改令牌的请求重试。
- 预期结果：首次删除返回 204 且响应体为空、`X-Request-ID` 可被 `UUID()` 解析；缺令牌或失配返回错误且设备仍在。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_library_http_contracts.py tests/integration/test_equipment_api.py` → **19 passed**，其中 `test_archive_restore_and_partial_patch_preserve_device_records` 断言 `status == 204`、`await removed.read() == b""` 与 `str(UUID(headers["X-Request-ID"])) == headers["X-Request-ID"]`；`test_equipment_crud_without_credentials_or_delete_approval` 覆盖带令牌删除路径。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/integration/test_library_http_contracts.py tests/integration/test_equipment_api.py` → 19 passed，退出码 0，上述断言仍成立。令牌失配分支由 `tests/backend/test_camera_presets.py::test_deletion_impact_rechecked_and_name_updates_are_transactional` 与 `::test_train_impact_changes_when_member_changes` 在同批 5 passed 中直接断言 `REVISION_CONFLICT`；缺令牌由 `DeleteConfirmation` 的 64 位十六进制模式在请求体校验阶段拒绝，无单独用例。
- 未覆盖项：令牌过期与并发删除的竞态；前端删除确认对话框。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-01_设备删除影响令牌与204回执/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜声明、服务与用例都在源码内，无单属附件。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-12-01_设备删除影响令牌与204回执/log.md`｜追加复跑记录与关键变化；实现与规则未改。

## 关键变化

- 2026-12-01（历史）：删除设备改为「影响回执 + 令牌」两段式，成功返回 204 空体。
- 2026-12-06（本轮）：从聚合归档日志 `2026-12-01_素材设备HTTP分层` 的 S3 拆出单一场景，复跑 HTTP 契约用例 19 条通过，按已完成归档。
- 2026-12-07：复跑 19 条 HTTP 契约用例通过，维持 completed。`astrophoto/equipment/devices/routes.py:90` 仍为 `RouteSpec("DELETE", "/equipment/{id}", remove, 204, ...)`。需求引用的 `docs/api/http/contracts.md:67` 随文档重构已改变行号，现行条目在「设备与设备组合」表的 `DELETE /equipment/{id}` 行。未覆盖：令牌过期、并发删除竞态与前端删除确认对话框。
