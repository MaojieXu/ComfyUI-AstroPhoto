# 公用节点统一归入公用节点组

## 当前状态

- 状态：已完成并归档（2026-12-06 判定）。
- 目标：文件来源、文件夹来源、汇集文件、提取文件与结果入库五个通用节点统一注册在 `AstroPhoto/Common Nodes` 分类下，节点标识与端口保持既有形态。
- 判定依据：本轮实跑节点注册用例 6 项通过，断言五个节点分类一致、来源与汇集端口类型、`AstroPhotoCollectResult` 输出素材 ID。
- 剩余工作：无（本场景范围内）。
- 未覆盖：真实宿主节点目录中的视觉分组与翻译显示未在本轮复核。

## 当前需求

- R1（已确认，2026-12-04 DEV 收尾决定）：公用节点统一归入 `AstroPhoto/Common Nodes`；依赖 Siril 的预览从通用节点迁入 Siril 插件注册。
- R2（已确认，2026-12-04 R7）：结果入库节点输出素材身份给前端，节点输出与源文件不变。

## 方案与决策

- 通用节点由 `nodes/registry.py` 的显式注册表和 `nodes/scientific.py`、`nodes/collect_result.py` 组成，Siril 节点由自己的 Bundle 注册，避免导入期副作用。
- 结果入库节点 `AstroPhotoCollectResult` 只接收正式结果端口，输出 `asset_id` 并回传 `astrophoto_asset_id`（`nodes/collect_result.py:5-31`）。
- 分类名与翻译键 `Common Nodes` 在 `locales/{zh,en}/main.json` 同步。
- 上述为 2026-12-04 历史决定，本轮按现行用例复核。

## 验收场景

### S1：五个通用节点分类与端口一致（关联 R1、R2）

- 前置条件：扩展已加载并注册节点；节点定义表可读。
- 操作与输入：读取五个通用节点的 Schema，比较分类、输出端口类型与结果入库节点输出。
- 预期结果：五个节点分类均为 `AstroPhoto/Common Nodes`；来源节点输出单一路径端口，汇集与提取输出 `FOLDER_PATH`；结果入库输出素材 ID。
- 当前验证：通过。本轮 `uv run pytest -q tests/nodes/test_registration.py` → **6 passed**；`tests/nodes/test_registration.py:227-230` 断言五个公用节点的 `category`，`:231-236` 断言来源/汇集端口形态，`:237` 断言 `main.js` 存在。
- 2026-12-07 复核：`uv run pytest -q tests/nodes/test_registration.py` → **6 passed**（退出码 0），上述断言位置未变。
- 未覆盖项：真实宿主节点目录的分组显示与中英文名称；节点拖放后的实际接线。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-12-04_公用节点统一归入公用节点组/log.md`｜单场景归档记录。
- 2026-12-07｜修改｜`.agents/features/archive/completed/refactor/2026-12-04_公用节点统一归入公用节点组/log.md`｜追加第七阶段复核命令与结果，并定位断言行号；未改实现与结论。
- 2026-12-04（历史）｜新增｜`nodes/registry.py`、`nodes/scientific.py`、`nodes/collect_result.py`；修改 `locales/{zh,en}/main.json`｜通用节点归组与注册。

## 关键变化

- 2026-12-04：收尾阶段把公用节点统一归入 `AstroPhoto/Common Nodes`，Siril 依赖的预览迁入插件（历史决定）。
- 2026-12-06：拆出本单场景，本轮实跑节点注册用例通过，判为已完成。
- 2026-12-07：第七阶段复核，复跑 6 passed，维持 completed；真实宿主的节点目录分组显示与中英文名称仍未验收。
