# 开库由面板请求触发而加载阶段不初始化

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：扩展加载（V3 `on_load`）只注册路由与绑定运行时，不在加载期创建数据根；用户打开 AstroPhoto 面板后由前端调用开库 API 才初始化。
- 进度：`on_load` 无落盘动作，仅注册一次；状态接口在未开库时返回 `not_open`。
- 剩余工作：无（路由注册与「未开库不建根」均有当前版本用例）。
- 待决定：无。

## 当前需求
- R1：前端打开面板后由前端调用开库 API，加载阶段不初始化存储（已确认，2026-12-05 用户确认 R2）。
- R2：未开库时 `storage.status=not_open`、`storage_instance_id=null`，能力含 `STORAGE_NOT_OPEN`（已确认，同上）。
- R3：导入、挂载等节点路径不得初始化存储（已确认，`AGENTS.md` 现行条文）。

## 方案与决策
- `on_load` 先复用已存在的运行时并直接返回，否则 `bootstrap(...)` 建立运行时并注册路由；不触碰数据根（`astrophoto/host/extension.py:40-60`）。
- `GET /storage` 在未开库时返回 `not_open` 快照，`POST /storage/open` 才启动后台尝试（`astrophoto/storage/routes.py:156-162`、`astrophoto/storage/lifecycle.py:236-250`）。
- 该决定取代了早期「扩展加载即首建」的方案（历史 D-08 → 2026-12-05 R2）。`docs/domains/storage.md:17` 记录现行说法。

## 验收场景
### S1：加载期不建根，面板开库后才就绪（关联 R1、R2）
- 前置条件：隔离空数据根，`ASTROPHOTO_HOME` 指向不存在目录。
- 操作与输入：`on_load()` 两次；查状态；再 `POST /storage/open`。
- 预期结果：加载后数据根仍不存在、状态 `not_open`；开库后 `ready` 并落库；状态路由只注册一次。
- 当前验证：通过。本轮 `uv run pytest -q tests/integration/test_status_api.py` → **3 passed**，其中 `test_v3_load_registers_once_and_browser_opens_the_library` 断言两次 `on_load` 共用同一运行时、状态路由唯一、开库后 `ready`；`test_route_conflict_leaves_unopened_data_root_intact` 断言路由冲突时根仍不存在。
- 未覆盖项：真实宿主 8188 下面板首次打开的实际请求序列；`STORAGE_NOT_OPEN` 能力字段的用例断言。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/refactor/2026-12-05_开库由面板请求触发而加载阶段不初始化/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization` 迁出（该 Feature 的 R2 原句）。判为已完成：加载期不落盘与开库后就绪两条均有当前版本集成用例本轮通过。
