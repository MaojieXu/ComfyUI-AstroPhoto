# 模块化节点接口 — DEV

## 开发进度
| 需求 | 状态 | 下一步 |
| --- | --- | --- |
| R1 — 模块化节点接入 | 开发中 | 继续统一试点预览接入，等待用户真实宿主预览确认。 |

## 实施方案
### R1 — 模块化节点接入
- 当前依据：ComfyUI 持有节点注册与执行；AstroPhoto 提供 V3 节点。Siril 已有自身的节点定义和显式注册表，能否复用或推广需要进一步分析。
- 相关位置：`__init__.py`、`nodes/`、`extension/siril/node_definition.py`、`extension/siril/registry.py`、`docs/domains/workflow.md`、`docs/domains/node-list.md`。
- 未完成：梳理不同节点与能力接入路径，明确公共责任和可变部分，形成可验证的接口设计。
- 修改记录：初始化 `.agents/features/2026-12-05-04-modular-node-interface/PRD.md`、`DEV.md`、`TEST.md`。

## 遗留问题
接口形态、覆盖范围及现有节点改造策略尚未确定；本轮未修改业务实现。

## 本轮设计分析

- 已分析宿主注册、通用科学节点、Siril 定义与注册、文件结果发布和典型单图/批量节点；方案及新能力接入示例见 `DESIGN.md`。
- 推荐以原生 V3 Schema、能力适配器和可选结果工具组合；上述设计仅为建议，尚未获得用户确认。
- 修改记录：新增 `.agents/features/2026-12-05-04-modular-node-interface/DESIGN.md`，更新 `DEV.md` 与 `TEST.md`；未修改业务代码。

## 已确认的实施计划（2026-12-05）

先记录两个现有节点的注册、端口、参数、预览、执行与结果行为；建立公共声明和显式模块注册；提取公共预览及会话设置；实现并测量独立统计显示拉伸；迁移现有 AutoStretch 和反双曲正弦拉伸节点；验证注册、原有工作流、输出、失败与取消、预览效果及实际耗时，真实宿主界面由用户预览确认。当前计划已获用户接受，尚未实施。

此前 `DESIGN.md` 以能力接入为中心的草案不代表本轮确认方案；以 PRD 本轮决定和本计划为准，实施前更新设计以消除冲突。

修改记录：更新 `.agents/features/2026-12-05-04-modular-node-interface/PRD.md`、`DEV.md` 和 `TEST.md`，记录已确认方案和计划；未修改业务代码。

## 已确认的目录组织

节点文件放在各能力模块下，两个试点继续使用 `extension/siril/nodes/autostretch.py` 与 `extension/siril/nodes/asinh.py`，节点声明和后端入口放在节点文件中；Siril 节点通过现有 `extension/siril/registry.py` 显式登记。公共节点接口及模块注册放在 `nodes/`；公共预览前端放在 `frontend/src/features/nodes/preview/`，显示统计等公共预览后端放在 `astrophoto/workflow/preview/`。公共接口具体文件名和拆分待实施设计确定。

Siril 的现有节点定义还供 `scripts/siril_locales.py` 和目录生成使用，重构时同步处理这些消费者；公共节点预览挂载目前位于 Siril 前端，应按方案调整归属。现有宿主只装配单个可选处理 Bundle，多 Bundle 支持不视为现成能力。

修改记录：更新 `.agents/features/2026-12-05-04-modular-node-interface/DEV.md`，记录目录决定和实现约束；未修改业务代码。

## 本轮实现与限制

公共声明实现于 `astrophoto/workflow/node_definition.py`，显式注册实现于 `nodes/registry.py`，宿主装配见 `astrophoto/host/extension.py`。ComfyUI 使用顶层 `nodes.py`，直接将可供离线工具导入的公共声明放在 `nodes/` 会发生名称冲突，故声明实现调整到 workflow，注册入口保留在 nodes。

两个试点 `extension/siril/nodes/autostretch.py`、`asinh.py` 已通过声明注册，保留原有结果与处理预览路径。公共统计显示拉伸位于 `astrophoto/workflow/preview/stretch.py`；`extension/siril/previews.py`、`preview_routes.py`、`schemas.py` 将两个试点的显示图接入该算法，显示设置独立于处理输入。

公共单图候选预览由 `astrophoto/workflow/preview/candidates.py`、`routes.py` 和 `frontend/src/host/declaredPreview.tsx` 支持发现和挂载；仅支持一个 IMAGE_PATH 输入、参数变化触发，须显式提供只写候选文件的安全函数。由于正式执行可能包含发布副作用，未将 `preview=True` 自动等同调用正式 backend；两个试点暂保留专用候选路径和前端节点映射，尚未迁移为统一候选接口。会话设置与公共组件位于 `frontend/src/features/nodes/preview/`，试点连接在 `extension/siril/frontend/`。

修改记录：新增或更新上述代码、`frontend/src/main.ts`、`frontend/src/i18n/locales/{en,zh}/sidebar.json`、`astrophoto/host/bootstrap.py`、`scripts/api_inventory.py`；新增 `tests/nodes/test_node_definition.py`、`tests/backend/test_preview_stretch.py`、`tests/integration/test_declared_preview.py`、`frontend/tests/components/DeclaredPreview.test.ts`，更新试点相关测试和 `frontend/tests/components/ScientificNodes.test.ts`；同步 `docs/development/node-interface.md`、`docs/README.md`、`docs/domains/workflow.md`、`docs/api/http/{contracts,routes}.md`、`docs/api/inventory.json`。

尚未覆盖：中文资源自动同步目前只消费 Siril 注册表；其他能力模块的声明还需接入通用翻译生成。当前普通节点若使用处理候选预览，需要显式编写或复用安全候选函数，未达到仅填写 `preview=True` 即可自动运行任意后端的目标。

## 归档交接（2026-12-05）

归档时 R1 仍记录为开发中；试点预览统一、其他模块翻译生成及真实宿主用户确认等仍需核对，见 DEV.md 与 TEST.md。 用户已确认保留未完成事项并归档；本次未重新执行完整 Feature 测试或将未验收项目标为通过。
