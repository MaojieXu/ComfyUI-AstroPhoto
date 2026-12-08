# 节点声明接入统一翻译生成与候选预览

## 当前状态

- 状态：**活动 / 未实现**（feature，2026-12-06 建档）。公共声明与两个试点已落地，非 Siril 模块的翻译生成与候选预览统一尚未实现。
- 目标与范围：新增能力模块只要按公共声明登记，就能自动获得中英文资源与候选预览，不需要再写 Siril 专用适配。范围限 `astrophoto/workflow/node_definition.py`、`astrophoto/workflow/preview/`、`scripts/siril_locales.py` 与 `nodes/registry.py`。
- 剩余与待决定：剩余为通用翻译生成脚本、候选函数契约收敛与试点迁移；待决定为其他能力模块是否需要独立 Bundle（当前宿主只装配单个可选处理 Bundle）。

## 当前需求

- R1（已确认）：公共声明承载 ID、分组、中英文名称与说明、输入输出、参数、预览配置与一个后端函数；新增节点在所属模块显式列表注册，公共入口汇总挂载。
- R2（已确认）：全部 Siril 节点迁移到公共声明，不保留长期双轨；节点 ID、端口、参数、工作流行为与输出契约保持不变（由「节点接口单轨迁移」承接主体）。
- R3（已确认）：翻译生成与候选预览不能只服务 Siril；其他模块的声明需要同样的中文资源生成与安全候选能力。

## 方案与决策

- 声明实现放在 `astrophoto/workflow/node_definition.py`、注册入口留在 `nodes/registry.py`，因为 ComfyUI 使用顶层 `nodes.py`，把可离线导入的声明放进 `nodes/` 会名称冲突（历史实施记录 2026-12-05）。
- 候选预览要求显式提供安全的候选函数（`node_definition.py:18-33` 的 `PreviewCandidate` 与 `PreviewConfig`），正式执行可能含发布副作用，不能把 `preview=True` 直接等同调用正式 backend。
- 中方资源生成当前只消费 Siril 注册表（`scripts/siril_locales.py:8,15`）；两个试点仍走专用候选路径与前端节点映射，未迁移为统一候选接口。

## 验收场景

### S1：非 Siril 模块声明自动获得中英资源（关联 R1、R3）
- 前置条件：一个非 Siril 的能力模块按公共声明新增一个节点。
- 操作与输入：执行资源生成与 `--check`，比对生成的中英条目。
- 预期结果：新节点在中英文资源中各出现一条，键对称、无缺键；不修改 Siril 注册表即可生成。
- 当前验证：**未执行**；静态核对显示生成脚本只读 Siril 注册表，非 Siril 声明不会被消费。

### S2：声明式候选预览覆盖普通节点（关联 R3）
- 前置条件：一个多输入或批处理节点，需要预览且不能直接调用正式执行。
- 操作与输入：按公共声明提供候选函数并在前端发现候选预览。
- 预期结果：预览候选被发现并只写临时候选文件，正式结果不受影响；不支持的节点明确不可用而不是静默用原图冒充。
- 当前验证：**未执行**；`frontend/src/host/declaredPreview.tsx` 只支持单 `IMAGE_PATH` 输入与参数变化触发，试点未迁移。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/2026-12-06_节点声明接入统一翻译生成与候选预览/log.md`｜建立单场景记录。
- 2026-12-06｜核对未改｜`astrophoto/workflow/node_definition.py:18-33`、`scripts/siril_locales.py:8,15`、`extension/siril/registry.py:171-185`、`frontend/src/host/declaredPreview.tsx`｜核对声明字段、翻译来源与候选预览限制。

## 关键变化

- 2026-12-06：从 `archive/2026-12-05-04-modular-node-interface/` 的 DEV.md「尚未覆盖」段与 PRD.md 试点段拆出本场景；节点双轨主体并入「节点接口单轨迁移」。
- 2026-12-05：用户确认公共声明内容与两个试点，并确认全部 Siril 节点迁移方向。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
