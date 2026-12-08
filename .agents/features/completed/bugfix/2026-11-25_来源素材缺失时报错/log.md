# 来源素材缺失时报错

## 当前状态

- 状态：已完成（2026-12-06 本阶段实测通过）。
- 目标：来源节点引用的素材在磁盘上消失时，节点以明确错误终止，不返回旧路径或空路径。
- 范围：文件来源节点对已登记素材的解析失败路径。
- 当前进度：实现存在且通过节点执行用例；本轮实际运行。
- 剩余工作：无（本场景范围内）。
- 待决定事项：无。

## 当前需求

- R1（已确认）：素材注销或原件被移除后，来源节点不得继续提供不可读路径。来源：历史记录 2026-11-25-07 的 PRD.md 第 26-27 行的来源与路径职责，以及 TC-chat3-001 的离线场景。
- R2（已确认）：错误需可识别（稳定错误码），由下游处理节点负责格式校验而不是在此吞掉。
- R3（未验证沿用）：画布上已选素材被移除时的界面提示属另一场景，不在本特征内。

## 方案与决策

- 实现：素材解析失败时抛出 StorageError SOURCE_NOT_FOUND，登记见 astrophoto/core/error_catalog.py 的 NOT_FOUND 集合。
- 取舍：不返回空字符串或最后已知路径，避免下游把不可读路径当成有效输入。

## 验收场景

### S1：已登记素材被移除后节点报错（关联 R1、R2）
- 前置条件：文件来源节点已成功解析某素材一次。
- 操作与输入：删除该素材对应的受管文件，再次以同一素材 ID 执行节点。
- 预期结果：节点以 SOURCE_NOT_FOUND 终止，不返回路径。
- 当前验证：已执行。`pytest tests/nodes/test_sources.py -q -p no:cacheprovider` 通过（含于 11 passed 的一次运行），test_registered_source_nodes_return_absolute_paths 在移除文件后断言抛出 SOURCE_NOT_FOUND。
- 未覆盖项：真实宿主中错误在画布与侧栏的呈现文案。

## 影响文件

- 2026-12-06｜新增｜.agents/features/completed/bugfix/2026-11-25_来源素材缺失时报错/log.md｜单一异常场景完成归档。
- 未改动：nodes/scientific.py、astrophoto/core/error_catalog.py、tests/nodes/test_sources.py。

## 关键变化

- 2026-12-06：从旧 Feature 2026-11-25-07-agent-knowledge-software 的 FR-chat3-001 与 TC-chat3-001 拆出异常场景。判为完成：需求已确认，当前版本有对应该场景的实测通过用例；界面呈现另记未覆盖。

- 2026-12-07：第七阶段复核（主 Agent）复跑本场景引用的用例，合并测试组 220 passed / 1 skipped；场景维持 completed。详见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-assets-import.md`。
