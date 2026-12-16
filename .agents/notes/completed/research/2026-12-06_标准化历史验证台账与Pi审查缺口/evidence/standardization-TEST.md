# 全项目标准化 — TEST

## 验证清单
| 需求 | 场景及预期 | 状态 | 验证入口 / 结果与限制 | Chat |
| --- | --- | --- | --- | --- |
| R1 | 生产码登记、HTTP 状态、节点短消息与节点内详情 | 通过（真实界面待用户预览） | 单元/组件/打包/真实宿主事件；详见下方记录 | |
| R2 | quiet 降噪、失败/慢请求、trace、导出脱敏 | 未执行 | 单元 + 隔离 HTTP + 真实宿主 | |
| R3 | 任务状态/取消/恢复/通知 | 未执行 | 组件 + 真实宿主 | |
| R4 | 30/90 天边界与排除条件 | 未执行 | 隔离数据根 | |
| R5 | en/zh、CJK、IEC | 未执行 | 组件 + 类型 + 真实宿主 | |
| R6 | 已知/未知/不支持版本 | 未执行 | 单元 + 真实宿主 | |
| R7 | 预览取消四类结果 | 未执行 | 组件 + 真实 Siril | |
| R8 | provenance 字段/无路径 | 未执行 | 集成 + 真实 Siril | |

## 测试入口
- `uv run pytest tests/backend tests/integration -m "not host"`
- `pnpm -C frontend typecheck` / `pnpm -C frontend test`
- `uv run ruff check ...`
- 真实宿主 8188、真实 Siril、真实 MCP 客户端（未执行）。

## 重要验证记录
- 2026-12-05：只读复核完成；待实现验证。

## 未验证事项
- 前端可见界面、真实宿主、真实 Siril、MCP 客户端、跨平台。

### 2026-12-05 验证记录
- `uv run pytest -q tests/backend`：717 passed, 57 skipped。
- `uv run pytest -q tests/integration -m "not host"`：308 passed, 1 skipped, 1 deselected。
- `uv run pytest -c mcp/pyproject.toml mcp/tests`：379 passed。
- `uv run pytest -q tests/packaging`：26 passed（重新生成 API 清单后）。
- `uv run ruff check ...`：通过。
- `pnpm -C frontend typecheck`、`pnpm -C frontend lint`：通过。
- `pnpm -C frontend exec vitest run tests/components/FormatBytes.test.ts`：通过。
- 新增定向测试：错误码覆盖、节点短消息、quiet 日志、诊断导出/脱敏、任务 30/90 天边界、版本三态、provenance。
- 未执行：真实 8188 宿主重启与界面、真实 Siril、真实 MCP 客户端、跨平台。前端任务面板/通知/诊断入口/版本提示/预览取消按钮未实现，等待用户确认 UI。

### 2026-12-05 真实宿主验证
- 8188 宿主重启后 `/astrophoto/v1/status` 200；`compatibility.state=supported`，components backend/frontend supported，Siril unavailable。
- `POST /storage/open` 200/ready；`POST /diagnostics/export` 200，zip 含默认文件；抽查 host.jsonl 不含 `C:/Users` 路径；无匹配/过大/原始输出确认由隔离测试覆盖。
- 新日志 `http.request` 格式与 quiet 降噪已在真实宿主样本确认；未执行真实 Siril 处理、真实 MCP 客户端和界面预览。

### 2026-12-06 前端与标准化复核
- `pnpm -C frontend exec vitest run`：46 files / 371 tests passed。
- `pnpm -C frontend typecheck`、`pnpm -C frontend lint`：通过。
- `uv run pytest -q tests/backend tests/integration -m 'not host'`：见本轮最终运行记录。存储恢复用例已修复：扫描后直接核对 sidecar 路径，连续 6 次通过；`tests/backend/test_storage_lifecycle_recovery.py` 33 passed。
- `uv run pytest -c mcp/pyproject.toml mcp/tests`：380 passed。
- `uv run pytest -q tests/packaging`：28 passed。
- 新增 TaskPanel 取消/搬迁/Agent 通知测试、诊断对话框测试、版本详情测试、预览取消组件测试、公共/Siril 错误词典一致性测试；审查修复后定向 19 项前端、16 项后端/诊断/节点测试通过。
- 新增 `test_frontend_translation_keys.py`（字面量 t() 公共/Siril 双语）、`test_mcp_boundary.py`（MCP tools 不导入扩展/业务库）、`Notify.test.ts`（4s/8s/Infinity）、runlog 未知字段用例、MCP 画布记录清理用例；修正 `states.unknown` 词条。
- 真实宿主：`GET /status` 返回 `supported`（ComfyUI 0.46.0、Frontend 1.59.6，Siril unavailable）；`POST /storage/open` ready；默认诊断 200 zip，host 日志无 Windows 路径；旧日志窗口导出 7,397 条 host 记录，无路径标记；raw 未确认 422，确认但无记录 404。
- 当前测试数据根 `storage_operations`/`direct_import` 均为 0，未产生可精简记录；边界由隔离数据根测试覆盖。
- 未覆盖：用户真实宿主界面预览、真实 Siril 处理/取消、真实 MCP 客户端、非 Windows 平台。

### 2026-12-06 收尾最终运行
- `uv run pytest -q tests/backend tests/integration -m 'not host'`：**1032 passed, 58 skipped, 1 deselected**。sidecar 用例已修复，完整恢复文件 33 passed；连续 6 次 sidecar 定向运行通过。
- `uv run pytest -c mcp/pyproject.toml mcp/tests`：**383 passed**。
- `uv run pytest -q tests/packaging`：**32 passed**。
- `pnpm -C frontend exec vitest run`：**48 files / 386 tests passed**。
- `pnpm -C frontend typecheck`、`lint`、`build`、`check:build`、`check:proxy`：通过。`check:proxy` 修正了过期的扩展数量和已不存在的 `/scripts/api.js` 预期。
- `uv run ruff check ...`：通过。
- 真实 8188（最终 PID 14736）：`/status` supported、开库 200、默认诊断 200 且 host/mcp 无 Windows 路径、MCP running；当前测试数据根任务为 0。
- 真实公共 MCP Client：`connection_status` 可读，`connect(role='verification-agent')` 返回 associated=true；不是外部产品客户端验收。
- 真实节点错误：对 `AstroPhotoAggregate` 触发 `STORAGE_UNAVAILABLE`，确认公共 `execution_error` 字段、原生节点裸码、节点底部入口、宿主详情对话框和诊断导出入口。
- 未验证：真实 Siril 处理/取消、外部 MCP 客户端、真实宿主界面预览、非 Windows、7 天日志容量。


### 2026-12-06 节点错误详情验证
- `frontend/tests/components/NodeErrorDetails.test.ts`：10 个场景，覆盖隐藏挂载、多个节点、连续失败、后台错误隔离、新运行/节点成功/工作流替换清除、裸码与自由文本、±5 分钟窗口、键盘入口、窄布局、删除释放、中英文和 Siril Bundle 文案、可靠字段。
- `frontend/tests/components/Diagnostics.test.ts`：错误详情窗口同时发送 `since/until`、默认不请求 raw；无匹配显示用户文案。
- 真实 8188：`AstroPhotoAggregate` 在 storage 未开时返回裸码 `STORAGE_UNAVAILABLE`，节点底部入口显示；点击打开宿主扩展对话框；导出按钮先关闭错误详情，再打开诊断对话框；实际请求包含 ±5 分钟 `since/until`、`include_raw_output=false`、`raw_acknowledged=false`，并成功下载 zip。

独立审查确认无阻断缺陷；审查中的低风险项已按 `DEV.md` 处理。真实宿主复测覆盖折叠错误后展开（节点高度从 118 增至 202）、中英文详情、宿主对话框关闭/导出诊断和浏览器复制路径；未把外部客户端的旧错误清除场景记为通过。

### R9 — 同盘导入排队
- 通过：tests/backend/test_import_planner.py 中同盘等待、取消和不同盘并行；tests/integration/test_photography_library.py 中宿主路径导入自动继续、排队取消及浏览器直传等待。
- 待复测：真实宿主重新启动后的验证；真实多物理磁盘环境。
- 通过：导入规划、存储初始化与素材库回归 151 passed；宿主路径、浏览器直传及两者混合同盘等待专项 3 passed；Ruff 通过。
- 真实宿主：已核对原 PID 16712/父进程及测试数据根，重启后 8188 和 8765 恢复，状态 ok，数据根 ready；未在真实多物理磁盘或真实浏览器并发流验证。

### R10 — 移除未结束任务数量限制
- 通过：隔离 HTTP 测试同时受理 18 个同盘导入，核对概览和最终回执；原有同盘排队与取消回归通过。
- 限制：执行线程上限仍为 16；大量同盘等待任务可能暂时占满工作线程，未验证大规模长时间负载。
- 通过：导入规划、存储初始化和素材库回归 153 passed；Ruff 通过。真实 8188 测试宿主已重启，数据根 ready。

### R11 — 移除来源节点重复文件列表
- 通过：SourceSync 与 CommonNodePreview 组件 22 项，包括本地文件夹和已登记子帧组的预览选择切换；前端 typecheck、lint、监听构建通过。
- 待用户确认：真实宿主界面与交互。

### R12 — 公共节点预览控制
- 通过：文件公共预览组件测试 18 项，前端 typecheck；显示拉伸和来源预览后端测试 16 项，Ruff。8188 重启后 M86 的 1/8、关闭显示拉伸请求返回 ready、582 × 440。
- 待复测：节点工作流恢复、RGB 通道、全部处理节点真实倍率与真实界面；本功能尚未完成或验收。
