# 素材库联调与 MCP 优化 — TEST

## 验证清单
| 需求 | 场景及预期 | 状态 | 入口 / 结果与限制 |
| --- | --- | --- | --- |
| R1 | 文件名辅助、不读取或写入 FITS 元数据、组参数与追加 | 未执行 | 待核对浏览器及宿主路径入口。 |
| R1 | 相同内容按用户选择导入、路径冲突、可选项目、来源文件保留、组合筛选未知值 | 未执行 | 需隔离数据，验证不会覆盖既有文件。 |
| R1 | 批量编辑与删除逐项反馈，单项失败后继续 | 未执行 | 验证仅更新选定字段及成功结果保留。 |
| R2 | 设备字段、组合归档与历史快照 | 未执行 | 对照前端、API 和 MCP。 |
| R2 | 适用关系、类型匹配、温差边界、尺寸通道、未知及替换 | 未执行 | 差异不阻止确认，需分类型准备数据。 |
| R2 | Bias 状态和风险提示、批量绑定与解除及部分失败 | 未执行 | 区分绑定与实际执行校准。 |
| R4 | 手动和自动收录、未知、仅默认 Binning 不收录、1°C 去重、多匹配、删除后重收录 | 未执行 | 包括先保存参数后绑定相机、相机删除。 |
| R4 | 应用已知值、素材参数独立、批量只应用匹配相机 | 未执行 | 验证更换组合后参数保留及提示。 |
| R5 | 多项目及不同文件夹引用、改名、非空文件夹与项目删除 | 未执行 | 核对影响和素材文件保留。 |
| R3 | Tool 同等能力、统一规则、删除影响与用户确认 | 未执行 | 待建立 Tool/API/前端清单。 |
| R1–R5 | 真实 ComfyUI 界面与 Pi MCP 主要流程 | 待用户确认 | 真实 Pi 已验证一次导入；更多真实 MCP 场景和界面确认的范围见下方记录。 |

| R6 | 工具契约不变：名称、参数、输入输出 schema、描述、注解在迁移前后逐项一致 | 未执行 | 以 docs/api/inventory.json 与打包契约测试为准，补齐描述字段。 |
| R6 | MCP 全量回归通过，覆盖分页续接、确认状态机、回执校验与错误码 | 未执行 | `uv run pytest -c mcp/pyproject.toml mcp/tests`，需 PYTHONPATH 含仓库根与 mcp/src。 |
| R6 | 依赖方向与死代码：无 clients→runtime 反向依赖、无空目录、ruff 干净 | 未执行 | `uv run ruff check mcp/src mcp/tests scripts`。 |
| R6 | 任务来源索引行为不变：记录冲突、存储不可用、显式 URL 模式跳过记录 | 未执行 | mcp/tests/test_http_sessions.py。 |
| R6 | 真实宿主：重启目标测试宿主后工具可用且任务来源记录仍可回查 | 未执行 | 需核对目标端口与数据根后执行。 |

| R6 | 工具契约不变：名称、参数、输入输出 schema、描述、标题、注解在迁移前后一致 | 通过 | 迁移后逐工具比对旧 `docs/api/inventory.json`：73 个工具仅 `source`/`source_line` 变化，另有 `library_find_calibration` 枚举顺序差异（取值集合不变）。打包契约 7 passed。`tests/packaging` 25 passed、1 failed：文档导航仅因其他 Chat 进行中的前端改名而指向缺失 `.tsx`，HEAD 基线通过；MCP 相关链接已修正。 |
| R6 | MCP 全量回归覆盖分页续接、确认状态机、回执校验与错误码 | 通过 | `PYTHONPATH=".;mcp/src" uv run pytest -c mcp/pyproject.toml mcp/tests`：371 passed。 |
| R6 | 依赖方向与死代码：无 clients→runtime 反向依赖、无空目录、ruff 干净 | 通过 | `uv run ruff check mcp/src mcp/tests scripts`：通过。`tools/__init__.py` 与 `runtime/__init__.py` 保留说明性包定义，无空模块。 |
| R6 | 任务来源索引行为不变：记录冲突、存储不可用、显式 URL 模式跳过记录 | 通过 | mcp/tests/test_http_sessions.py 记录冲突与回查、mcp/tests/test_target_discovery.py。 |
| R6 | 真实宿主：重启后工具可用且任务来源记录仍可回查 | 通过 | 8188 测试宿主重启（Pid 69748），8765 MCP 可用；8 分类/20 library 工具，`connection_status` ready，未知道具任务返回 `TASK_ORIGIN_UNKNOWN`，设备/预设创建、影响确认删除，项目建目录/读取/影响确认删除通过。canvas、workflow、node 真实工具未额外执行（代码未改）。 |
| R6 | 相关集成回归无新增失败 | 通过（有限范围） | 与 HEAD 基线逐项比对：HEAD 本身有 20 项失败（设备公开 API 7、素材与删除 13）。当前工作树另有其他 Chat 未提交的 `astrophoto/` 修改（如 `astrophoto/api/dispatch.py` 改为 `runtime.runlog`），使 6 个使用简易 runtime 的集成测试失败；本 Feature 未修改 `astrophoto/`，这些失败不属于本次分层。library_mcp 与 unified_asset_removal 的 MCP 相关失败集合与 HEAD 基线一致。 |

## 测试入口
现有候选：tests/integration/test_equipment_api.py、tests/backend/test_equipment.py、mcp/tests/test_equipment.py、mcp/tests/test_library_tools.py（原 test_catalog_tools.py）。素材、校准、项目、前端及跨入口测试待盘点。

## 重要验证记录
本轮整理文档，未运行测试或联调；现有行为不因需求确认而被视为已实现或已验收。

## 未验证事项
全部清单场景、真实宿主和 Pi、用户预览均未执行；预设表具体设计、文件名辅助、交互和部分失败契约待评估。

## 本轮验证记录
- 前端类型检查和 lint 通过；素材库及设备浏览器组件测试 105 passed。后续通知与侧栏风格调整的定向组件测试 3 passed；真实宿主界面仍待用户预览。
- MCP 全量测试 371 passed；随后项目及素材相关重构分别完成 101 passed、142 passed 的定向回归。设备影响确认相关测试另有隔离公开 API 测试通过。
- 素材、校准、项目、HTTP 和浏览器直传相关回归 129 passed；前述失败的旧契约测试按确认规则更新后通过。设备、预设及其他针对性测试分别记录于执行结果。
- 接口清单和文档导航 11 passed，生成记录为 144 HTTP、73 本地 MCP Tool；Pi 联调脚本模拟测试 5 passed。
- 已核对并重启 8188 测试宿主，数据根为 .artifact/pi-test-data/library-546109d078ce4aaeaeb2d5b8ef2941a1/data；原 .artifact/.astrophoto 保留。真实 Pi 1.7.0 自然语言素材导入通过：任务完成、公开 API 核对素材且清理完成，记录位于 .artifact/pi-astrophoto-smoke/20261205T090933Z-300d6188f84d459a8445a84df731f465/。
- 上述真实 Pi 测试只覆盖一次图像素材导入，不代表所有设备、校准、批量和项目前后端流程已验收。真实 MCP 更多场景正在核对；用户界面预览待确认。
- 真实 MCP HTTP：在 .artifact/pi-test-data/library-546109d078ce4aaeaeb2d5b8ef2941a1/data 的隔离宿主上，验证设备技术字段创建/读取/修改、预设创建与查询、设备组合、项目多层文件夹、图片导入和项目引用，以及素材、项目、预设、组合、设备删除影响和确认；测试对象清理后列表为空、受管文件不存在、待清理队列为 0。该检查使用真实 MCP 客户端，不等同 Pi 对所有场景的自然语言验证。
- 真实测试发现已删除组合仍出现在设备删除影响中；已修复为排除已删除组合、保留归档组合，并以设备后端测试验证 20 passed。修复后真实宿主需重启并复测。
- 用户指出风格及宿主通知问题；本轮将高级筛选收进原筛选弹层、按需启用批量选择，预设及批量区域沿用现有样式，并通过宿主 toast 汇报操作事件。通知、筛选及批量选择定向组件测试 3 passed；真实界面视觉仍待用户预览确认。

## 最终增量验证
- 修复用户指出的通知与侧栏风格问题后，前端 typecheck、lint 通过；最新素材与设备浏览器组件测试 106 passed，包含批量失败通知与批量解除仅提交已绑定目标的用例。
- 最新设备、相机筛选、预设、校准及项目定向回归 40 passed；Ruff 通过。素材、直传和相关 HTTP 完整回归 129 passed；MCP 全量 371 passed，之后相关项目及素材重构各自的定向回归 101 和 142 passed。
- 真实 MCP 复测已删除组合不再出现在设备影响和使用摘要中，归档组合仍出现；测试设备及组合经影响确认删除，复查列表为空。测试宿主最新后端已重启、隔离数据根 ready，camera_id 无效值经公开 HTTP 返回 422。
- 最新接口快照与文档导航 11 passed；Pi 自然语言导入和清理 1 次通过。Pi 对设备、预设、校准、项目和批量的自然语言流程尚未逐项验证；真实 ComfyUI 界面仍需用户自行预览确认。
