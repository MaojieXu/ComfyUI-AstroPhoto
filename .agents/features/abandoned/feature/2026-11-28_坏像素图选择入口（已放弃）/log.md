# 坏像素图选择入口（已放弃）

> 归档说明：本日志由 2026-12-06 第五阶段从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（`PRD.md` R14 与 R15）提取生成。原文件保留未删除，处置记录见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-05-build-siril-b.md`。

## 当前状态
- 状态：已放弃（abandoned，2026-12-06 整理）。R14 的「坏像素图选择归入校准分类」被 R15 取消。
- 目标（原）：把原「素材」分类改名为「数据输入」，并为坏像素图提供独立选择入口，归入 Siril 的校准与坏像素分类。
- 放弃原因：R15 不再提供坏像素图流程，因此不存在需要用户选择的坏像素图素材类型；分类改名保留但不再登记该类型。
- 遗留：`extension/siril/locales` 与生成脚本各留一处 `AstroPhotoBadPixelMapSource` 相关文字，无节点、无翻译键入口。
- 状态判定不依赖真实宿主。

## 当前需求
- R1（原，已确认 2026-11-28 @chat1，已被替代）：坏像素图作为可选素材类型，入口放在校准与坏像素分类。
- R2（现行，已确认）：坏像素图不作为独立素材类型或选择器；校准节点按 R26 直接接收用户提供的坏像素图文件路径。

## 方案与决策
- 原方案：新增坏像素图来源控件，复用素材选择器。
- 放弃原因：中间产物需要额外的登记、筛选与生命周期管理，收益低于「节点内自动检测」。
- 影响：`frontend/src/features/nodes/sources/fitsSource.tsx` 没有坏像素图类型；`scripts/siril_locales.py` 的排除键 `AstroPhotoBadPixelMapSource` 是历史残留，不在注册表中。
- 来源为 2026-11-28 历史记录与本轮静态核对，不含新决定。

## 验收场景

### S1（已撤销）：坏像素图选择入口
- 原前置条件：坏像素图素材类型已注册。
- 原操作与输入：在校准与坏像素分类中打开坏像素图选择器。
- 原预期结果：可选择已登记的坏像素图并交给修复节点。
- 当前验证：不适用（需求已放弃）。静态核对：`fitsSource.tsx` 的来源类型只有文件与文件夹；注册表 66 项无坏像素图节点或选择器；`scripts/siril_locales.py:22` 仍把 `AstroPhotoBadPixelMapSource` 从翻译对比中排除，属残留键。本轮未运行 pytest、未启动宿主。
- 未覆盖：无（入口已无载体）。

### S2：坏像素图仅作为校准节点输入（关联 R2）
- 前置条件：校准节点已注册。
- 操作与输入：把坏像素修复方式切到「坏像素图」并连接文件路径。
- 预期结果：缺少该路径时拒绝执行，存在时传 `-cc=bpm <path>`。
- 当前验证：静态核对成立（`calibration.py:32,182,239`）。未执行真实 Siril。
- 未覆盖：真实宿主的端口显示与缺失提示。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/abandoned/feature/2026-11-28_坏像素图选择入口（已放弃）/log.md`｜记录被 R15 取消的选择入口需求。
- 未改动：`frontend/src/features/nodes/sources/fitsSource.tsx`、`scripts/siril_locales.py`、`extension/siril/nodes/calibration.py`、历史源目录。

## 关键变化
- 2026-11-28：用户先确认坏像素图选择归入校准分类（R14）。
- 2026-11-28：R15 取消坏像素图流程，改为单节点自动检测修复。
- 2026-12-06：从归档提取并判 abandoned；`AstroPhotoBadPixelMapSource` 残留键记入本日志，未改脚本。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
