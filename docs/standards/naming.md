# 分层命名与自动准入

[开发规范](../development.md) · [Python 规则](../../scripts/standards/naming.py) · [前端语义规则](../../src/frontend/eslint/naming-semantics.mjs) · [专项用例](../../tests/unit/standards/)

## 适用范围

Python 业务检查覆盖根入口、`src/astrophoto/`、`src/astrophoto_software/` 和公共及软件测试。前端由 ESLint 检查 TS、Vue 和测试。开发脚本执行 Ruff 和工具自测，不把检查器内部的 AST 对象当作业务对象。行数、词数、增长量不做质量门槛。

**职责域由路径或所属类型给出。** 域内每个可独立命名的业务对象表达三个语义位置。一个位置可以由复合词承担。私有前缀、数字、无意义的中间词和重复的域名都不能补齐语义。不要把前缀机械复制到每个符号。

| 对象 | 应表达的内容 | 示例 |
|---|---|---|
| 包、目录、文件 | 所属系统 / 能力 / 文件职责，可由父目录提供前两项 | `core/filesystem/operations.py` |
| 函数、异步函数、方法、私有或嵌套函数 | 动作 / 限定 / 对象 | `load_asset_image`、`_read_runtime_document` |
| 条件、布尔参数、判定方法 | 谓词 / 主体 / 条件 | `is_session_available`、`should_replace_destination` |
| 类、抽象接口、模型 | 主体 / 用途 / 角色 | `RuntimeSettingsManager`、`AssetImageReader` |
| 异常、错误码、枚举 | 主体 / 失败场景或分类 / 类型，枚举成员由父类限定维度 | `StartupConfigurationError`、`ApplicationErrorCategory.NOT_FOUND` |
| 类型别名、泛型 | 主体 / 用途 / 表示，泛型形参说明类型角色 | `AssetImportRecord[T]`、`TAssetRecord` |
| 变量、形参、实例成员、属性 | 主体 / 场景或方向 / 对象 | `asset_import_session`、`output_image_pixels` |
| 会话、锁、句柄、流、进程 | 归属 / 用途 / 资源种类 | `preference_state_lock`、`session_log_stream` |
| 路径、文件、存储键 | 所属对象 / 位置或目标 / 表示 | `preference_document_path`、`storage_relative_key`、`runtime_log_dir` |
| 常量、数值 | 边界或用途 / 量 / 单位 | `MAX_DOCUMENT_BYTES`、`asset_upload_timeout_seconds` |
| 集合、映射 | 主体 / 内容 / 复数、集合角色或索引维度 | `closed_log_entries`、`asset_records_by_identifier` |
| 回调、事件 | 主体 / 操作 / 回调角色或已发生的事实 | `media_settings_listener`、`asset_import_completed` |
| 节点声明 | 算法或业务 / 具体对象 / 端口或参数角色 | `ASSET_IMAGE_INPUT`、`AUTO_STRETCH_DEFINITION` |
| 测试、夹具 | 被测对象 / 情景 / 可见结果，夹具说明资源与用途 | `test_import_rejects_missing_source`、`policy_repository_root` |
| 前端类型、组件、文件 | 业务对象 / 交互目的 / 类型或组件角色 | `AssetImportDialog` |
| 前端状态、属性、事件、挂载键 | 作用域 / 使用目的 / 状态、事件或稳定身份 | `isAssetImportPending`、`assetImportSessionId` |

`session` 与 `editingSession` 都没有说明具体对象。文件导入会话、数据库事务和 Vue 重建组件所用的标识分别命名，不把整个会话对象当作键。方向词使用 `source/destination`、`input/output`、`previous/current`，含义分别是搬运、变换、时间。单位描述真实取值，改名不得顺便改精度或换算。

## 检查如何裁决

- Python 按 AST 上的声明、作用域、装饰器、已知返回类型和资源构造器判定。NAM001～020 覆盖拼写、基本对象类别、目录、测试、日志及环境变量。NAM021～030 检查动作、限定、对象、模糊词、缩写、重复、私有函数与布尔语义。NAM031～043 检查记录、接口、属性、夹具、回调、事件、节点、集合、映射、路径、单位、资源和方向。前端由 `astrophotoNaming/naming` 输出具体原因。
- 动作、谓词、角色与禁用词在规则文件中维护。`load_image` 缺少限定，`process_input_data` 只有表面结构，`get_asset_status() -> bool` 混淆状态与判断。不能靠补 `data`、`helper` 或数字修复。
- 外部调用和上游定义不参与检查。只对可识别的 Python 协议、宿主入口、pytest 注入及导入来源明确的外部基类接口保留固定拼写。项目定义的类、字段、额外参数、方法体和导入别名继续检查。同名、`@override`、回调注册、公开发布都不能单独证明名称来自第三方。前端区分传输键和本地别名。
- Google Style Docstring 用英文说明职责。DOC001 检查摘要，002～004 检查 Args 内容、签名对应与重复，005～006 检查 Returns 和 Yields，007 检查结构，008 检查语言。简单转发和直接属性按实际语法裁决。测试函数用场景及断言说明意图。
- 脚本能证明结构、已知类型和明确契约。自动推断不了术语是否符合业务、换算是否正确、异常后是否可重试。这些由实现者核对调用方，用行为测试验证。不得为了通过检查添加空转包装函数。

## 从业务事实确定名称

先读产生值的表达式，再查消费者如何使用它。以[共享词表](../../scripts/standards/vocabulary.json)区分素材和媒体、调度任务和业务操作、会话和事务、物理身份和检索键、试算和显示。Python 与前端共享填充后缀、部分时间和容量单位。词表中的术语释义用于人工判断，业务语义由逐文件阅读核实。

| 现场证据 | 应避免 | 有对应证据时可用 |
|---|---|---|
| 从解码后的图像形状取得列数 | `width_record_value` | `source_image_width_pixels` |
| 只累计失败样本 | `failures_record_value` | `failed_sample_count` |
| 线程列表，调用者逐个等待结束 | `overlapping_threads_record_values` | `concurrent_worker_threads` |
| 已解析的基准测试产物目录根 | `artifact_root_record` | `benchmark_artifact_root` |
| 数据库连接上的事务与导入页会话 | `session` | `asset_write_transaction`、`asset_import_session` |
| 通过校验但未分配修订号，随后保存并替换运行快照 | 把所有阶段都称为 `current` | `candidate_preference_document`、`next_preference_document`、`current_runtime_settings` |
| 返回锁对象，由调用端进入上下文时加锁 | `_acquire_preference_lock` | `_create_preference_lock` |
| 扫描失败时直接抛出原异常，没有记录日志 | `report_directory_scan_failure` | `raise_directory_scan_error` |
| 遍历关联字段名，检查它们能否对外公开 | `k` | `related_field_name` |
| 收到 UTF-8 字节，解码后检查 JSON 根类型 | 校验前就称 `object` | `input_json_bytes` → `decoded_json_value`，校验后的 `decode_json_object` 可保留 |

方向词成对使用。搬运看来源和目的地，计算看输入和输出，断言看预期和实际，发布看暂存和正式状态。单纯转交同一路径不证明已经发布。查询名若实际创建目录或提交事务，先确认副作用属于谁，保持操作与执行顺序。不得为消除提示擅改业务流程。

**策略值按用途归属。** 已有配置或协议定义优先。独立策略在决策模块命名一次，写明量及单位。锁等待 2 秒与工作线程数 2 分别命名。同值不代表同一策略。对 `ndarray.size >= 8_000_000` 先确认比较的是数组元素数，多通道图不能直接写成像素数。业务状态、模式和错误码先查枚举或协议所有者。保留索引、数学定义、协议样例和测试期望的可读性，禁止把断言期望改为从被测实现读取。

检查切片、公式和特殊返回值。`candidates[:10]` 的 10 是公开数量上限，文件名 `[:-5]` 依赖固定扩展名长度。连接预算中的池数与预留连接数要分开命名。即使脚本跳过 0，也要查它是否表示无效端口等特殊状态。对外错误码及协议字段保持原拼写。

## 诊断与证据

Python 检查器只读源码。E0 表示明确的结构或词义规则，E1 表示已识别的类型或来源。两者均阻断。SEM001～004 检查填充后缀、双泛称、来源与表示冲突、重复短语。UNT001 检查已知单位冲突。DOC009、010、015 检查参数名复述和空泛模板。ENG001 表示无法解析，该文件的其他规则尚未执行。

例如 `from io import BufferedWriter` 的子类实现 `write` 时保留方法名。普通类的 `write`、子类自定的形参及局部变量仍受检。静态分析无法确定的动态继承、再导出或协议拼写，须查真实消费者并报告，不自动放行。HTTP、MCP、TOML 等外部键与 Python 属性分别核实，不为改名破坏协议。

脚本不裁决业务方向、隐含策略、魔法值、副作用与说明是否贴切。逐文件核对，即使零诊断也要读完。禁止为通过检查拼凑词语、添加空转包装或绕开检测。

单人和并行整改采用相同验收标准。并行时按[契约与分工](../development.md#契约与分工)分配文件。跨模块改名先确定统一拼写，由各文件负责人同步，主 Agent 对照实际声明、调用方和测试验收。外部键与内部符号分别核实。

## 本地检查

Windows 逐文件整改使用[专用入口](../development.md#命名任务的-windows-入口)。下列是独立 uv 的项目命令。

```powershell
uv run --no-sync python scripts/check_standards.py
uv run --no-sync python scripts/check_standards.py --list-files
uv run --no-sync python scripts/check_standards.py --summary --format json
uv run --no-sync python scripts/check_standards.py --path src/astrophoto/core --path tests/unit/core
uv run --no-sync python scripts/check_standards.py --path tests --rule NAM004 --format json
uv run --no-sync python -m pytest tests/unit/standards -q
uv run --no-sync python scripts/check_policy.py --base HEAD
pnpm -C src/frontend lint
```

清单包含选区内未跟踪文件及零诊断文件。`--path` 可重复，`--rule` 选规则族或编号，解析错误始终保留。JSON 的 `errors` 列出诊断，`--summary --format json` 按 `modules` 汇总文件数和各规则族的诊断数，每条诊断只归入一个模块，同一个符号可能触发多条规则。零违规返回 0，任一违规返回 1，参数或输入无效返回 2。

## 规则维护

本地与 CI 默认检查全部 Python 范围。不区分新旧，不抵扣历史问题，不设文件、符号或字段豁免。规则维护与业务改名分开提交。[策略检查](../../scripts/check_policy.py)继续保护检查器、CI、前端和翻译基线。维护任务按受信事件或 `standards-maintenance` 标签核实。
