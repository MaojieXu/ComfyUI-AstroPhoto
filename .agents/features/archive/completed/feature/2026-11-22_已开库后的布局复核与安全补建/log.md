# 已开库后的布局复核与安全补建

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：已开库实例的 `POST /storage/init` 只核对布局并补齐安全缺项（如 `storage/<ws>/outputs/`），缺身份、缺数据、证据冲突或存在依赖时一律拒绝建目录。
- 进度：复核返回四项 `checks`、`created` 与 `data_root`；只补 `_layout_gaps` 判定的空必需子目录。
- 剩余工作：无（后端路径有当前版本用例组）。
- 待决定：无。

## 当前需求
- R1：`init` 复核配置、数据库、锁目录与所有启用工作区的实际布局，返回 `checks`（`config`/`database`/`storage`/`runtime` 四项）与 `created`（已确认，历史 D-08 五组检查在现行实现中的残余，工作区与缓存并入了运行时核对）。
- R2：只补归属明确、无在途操作依赖的空必需子目录，其余一律拒绝建目录（已确认，`docs/domains/storage.md:145-150` 的现行契约）。
- R3：持工作区租约或锁目录在获取后被替换时返回 `STORAGE_BUSY`，缺项保留（已确认，同上）。
- R4：重复调用返回 `created=[]`（已确认，同上）。

## 方案与决策
- `ensure_layout` 先取全部工作区租约再取工作区总锁，随后复检锁目录与设置/工作区集合是否漂移，最后才 `mkdir` 缺项目录（`astrophoto/storage/runtime.py:270-292`）。
- `POST /storage/init` 保持 `body_required=True` 且先做请求校验再写盘（`astrophoto/storage/routes.py:173-174`）。
- 以上为历史决定，本轮无新增取舍。

## 验收场景
### S1：已开库后复核并只补安全缺项（关联 R1–R4）
- 前置条件：已就绪数据根；分别制造缺 `storage/<ws>/outputs/`、缺身份/数据文件、缺已登记素材目录、持工作区租约、锁目录被替换、并发调用。
- 操作与输入：`POST /storage/init`（或 `POST /storage/open` 已开库时的等价调用）。
- 预期结果：仅补齐安全缺项并列入 `created`；缺身份/数据或证据冲突时报错且不建目录；租约占用返回 `STORAGE_BUSY`；重复调用 `created=[]`。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_storage_init.py -k "init_confirms or init_preserves or cannot_recreate or defers_repair or concurrent_init or reentry_preserves or init_uses_effective or init_does_not_replace or init_rechecks"` → **13 passed**；`uv run pytest -q tests/integration/test_storage_api.py` → **64 passed**，含 `test_storage_init_validates_request_before_writing`（先校验后写盘）。
- 未覆盖项：真实宿主下的 `init` 回执展示；历史 MCP 回执口径已作废（见下）。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-11-22_已开库后的布局复核与安全补建/log.md｜单一场景归档记录。
- 2026-12-06｜未搬迁｜archive/2026-11-22-01-mcp-storage-init/assets/dev/host-init.json｜含 10 条 MCP `init` 回执，主属 MCP 初始化场景（另一区间），本场景不持有。

## 关键变化
- 2026-12-06：由归档 Feature `2026-11-22-01-mcp-storage-init` 迁出。判为已完成：13 + 64 例本轮实跑通过，覆盖只补安全缺项、拒绝缺失证据、租约 `STORAGE_BUSY`、并发收敛与重复调用。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
