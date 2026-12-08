# 拆分坏像素修正节点（已放弃）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`PRD.md` R12 与 R15、`SIRIL-CALIBRATION-PROPOSAL.md`）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-b.md`。

## 当前状态
- 状态：已放弃（abandoned，2026-12-06 整理）。用户以 R15 明确改为单个节点内切换普通/CFA。
- 目标（原）：分别提供单张与批量两个坏像素修正节点，各自接收文件与文件夹路径、相同暗/亮阈值，内部准备 Siril 序列。
- 放弃原因：两个节点的参数完全相同，唯一差别是输入类型；合并后由端口与类型选项表达，避免重复节点与重复文案。
- 遗留：无代码待办；现行单节点已含普通/CFA 选项与四端口。
- 状态判定不依赖真实宿主。

## 当前需求
- R1（原，已确认 2026-11-28 @chat1，已被替代）：单张与批量坏像素修正作为两个独立节点。
- R2（现行，已确认）：单个坏像素修复节点，输入文件或文件夹二选一，普通/CFA 类型可选，两个阈值，输出对应结果（R15、R25）。

## 方案与决策
- 原方案：两个节点分别对应 `find_cosme`/`seqfind_cosme` 与 `find_cosme_cfa`/`seqfind_cosme_cfa`。
- 现行方案：一个节点按 `image_type` 选择普通或 CFA 命令，按输入端口选择单张或批量（`extension/siril/nodes/bad_pixels.py:15-16,38`）。
- 影响：不适用的输出槽以阻塞值占位以保留连线，端口顺序固定为文件路径、文件夹路径。
- 来源为 2026-11-28 历史记录与本轮静态核对，不含新决定。

## 验收场景

### S1（已撤销）：两个独立坏像素修正节点
- 原前置条件：两个节点均已注册。
- 原操作与输入：分别在单张节点连文件、在批量节点连文件夹并运行。
- 原预期结果：各自输出当前图像或结果文件夹，阈值语义一致。
- 当前验证：不适用（需求已放弃）。静态核对：注册表只有 `AstroPhotoSirilBadPixelRepair` 一个坏像素节点；`tests/nodes/test_registration.py` 断言其输入顺序 `["image_path", "folder_path", "image_type", "cold_sigma", "hot_sigma", "astrophoto_result_scope"]` 与输出类型 `["IMAGE_PATH", "FOLDER_PATH"]`。本轮未运行 pytest、未启动宿主。
- 未覆盖：无（拆分形态已无载体）。

### S2：单节点内表达单张与批量（关联 R2）
- 前置条件：源码树可读。
- 操作与输入：读节点 Schema 与执行入口。
- 预期结果：单张与批量共用节点，`image_type` 决定命令，未使用的输出返回阻塞值。
- 当前验证：静态核对成立（`bad_pixels.py`、`extension/siril/node.py` 的 `path_output`）。未执行宿主连线验证。
- 未覆盖：真实宿主的端口禁用与连线保持。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/abandoned/feature/2026-11-28_拆分坏像素修正节点（已放弃）/log.md`｜记录被 R15 替代的拆分节点需求。
- 未改动：`extension/siril/nodes/bad_pixels.py`、`extension/siril/registry.py`、`tests/nodes/test_registration.py`、历史源目录。

## 关键变化
- 2026-11-28：用户先确认单张与批量两个坏像素修正节点（R12）。
- 2026-11-28：R15 合并为一个节点并取消坏像素图流程。
- 2026-12-06：从归档提取并判 abandoned；不判 completed，因为从未按「两个节点」形态实施或验收。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
