# 校准与坏像素十三节点（已放弃）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`PRD.md` R13 与 R15、`SIRIL-CALIBRATION-PROPOSAL.md`）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-b.md`。

## 当前状态
- 状态：已放弃（abandoned，2026-12-06 整理）。13 个专用节点的划分被 R15 与后续 R24/R26 取代。
- 目标（原）：按已确认方案适配 13 个校准与坏像素节点，单张与批量分别用文件与文件夹，自动检测与按坏像素图修复分开，提供外部 `.lst` 选择。
- 放弃原因：13 个节点按命令切分，用户需要先判断该用哪条命令；后续决定改为按业务任务切分（校准一个节点、坏像素一个节点、X-Trans、CFA 平场各一个单张节点）。
- 遗留：无代码待办；现行「01 预处理/01 校准与坏像素」分组为 4 个节点。

## 当前需求
- R1（原，已确认 2026-11-28 @chat1，已被替代）：13 个校准与坏像素专用节点，界面不暴露通用 CLI 控件。
- R2（现行，已确认）：校准单张与批量合并为一个节点（R26）；坏像素修复统一为一个节点（R15）；X-Trans 与 CFA 平场各保留一个单张节点（R27 与 R26 第二段）。

## 方案与决策
- 原方案：按 `calibrate`/`calibrate_single`/`find_cosme`/`find_cosme_cfa`/`seqcosme`/`seqcosme_cfa`/`find_hot`/`fix_xtrans`/`grey_flat` 等命令逐个建节点。
- 现行方案：按业务任务合并，命令差异由端口与选项表达；校准节点的选项由 R26 逐个列出并写入 `docs/domains/siril.md:55`。
- 影响：节点数从 13 降到 4；命令仍以元数据存在，参数提示可按命令查询。
- 来源为 2026-11-28 历史记录与本轮静态核对，不含新决定。

## 验收场景

### S1（已撤销）：13 个校准与坏像素专用节点
- 原前置条件：宿主加载扩展。
- 原操作与输入：浏览「校准与坏像素」分类并逐个连接运行。
- 原预期结果：13 个节点分别对应一条命令，外部 `.lst` 可作为输入选择。
- 当前验证：不适用（需求已放弃）。静态核对：`tests/nodes/test_registration.py` 的节点分类 `Counter` 断言「01 Preprocessing/01 Calibration and Defects」为 4 个节点，对应 `calibrate`、`find_cosme`、`grey_flat`、`fix_xtrans`；`registry.py` 无 `seqcosme`、`find_hot`、`cosme` 节点。本轮未运行 pytest、未启动宿主。
- 未覆盖：无（13 节点形态已无载体）。

### S2：现行 4 节点覆盖同类任务（关联 R2）
- 前置条件：源码树可读。
- 操作与输入：核对四个节点的 Schema 与命令映射。
- 预期结果：校准含偏置/暗场/平场与坏像素修复选项；坏像素修复含普通/CFA 与两阈值；X-Trans 与 CFA 平场为无参数单张节点。
- 当前验证：静态核对成立（`calibration.py`、`bad_pixels.py`、`xtrans.py`、`flat.py`）。未执行真实 Siril。
- 未覆盖：真实 Siril 下 13 条命令的实际产物差异；用户界面验收。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/abandoned/feature/2026-11-28_校准与坏像素十三节点（已放弃）/log.md`｜记录被合并方案取代的 13 节点需求。
- 未改动：`extension/siril/nodes/{calibration,bad_pixels,xtrans,flat}.py`、`extension/siril/registry.py`、`tests/nodes/test_registration.py`、历史源目录。

## 关键变化
- 2026-11-28：用户先确认 13 个专用节点方案（R13）。
- 2026-11-28：R15 取消坏像素图与拆分修复节点；R24 要求按业务化原则重设计全部 Siril 节点。
- 2026-11-28：R26/R27 定下校准合并节点与两个单张节点。
- 2026-12-06：从归档提取并判 abandoned；不判 completed，因为从未按 13 节点形态实施或验收。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
