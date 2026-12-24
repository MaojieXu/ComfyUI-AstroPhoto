# 分层命名与自动准入

[开发规范](../development.md) · [Python 规则](../../scripts/standards/rules.toml) · [前端语义规则](../../src/frontend/eslint/naming-semantics.mjs) · [专项用例](../../tests/unit/standards/)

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
| 测试、夹具 | 被测对象 / 情景 / 可见结果，夹具说明资源与用途 | `test_core_ignores_matching_history`、`policy_repository_root` |
| 前端类型、组件、文件 | 业务对象 / 交互目的 / 类型或组件角色 | `AssetImportDialog` |
| 前端状态、属性、事件、挂载键 | 作用域 / 使用目的 / 状态、事件或稳定身份 | `isAssetImportPending`、`assetImportSessionId` |

`session` 与 `editingSession` 都没有说明具体对象。文件导入会话、数据库事务和 Vue 重建组件所用的标识分别命名，不把整个会话对象当作键。方向词使用 `source/destination`、`input/output`、`previous/current`，含义分别是搬运、变换、时间。单位描述真实取值，改名不得顺便改精度或换算。

## 检查如何裁决

- Python 按 AST 上的声明、作用域、装饰器、已知返回类型和资源构造器判定。NAM001～020 覆盖拼写、基本对象类别、目录、测试、日志及环境变量。NAM021～030 检查动作、限定、对象、模糊词、缩写、重复、私有函数与布尔语义。NAM031～043 检查记录、接口、属性、夹具、回调、事件、节点、集合、映射、路径、单位、资源和方向。前端由 `astrophotoNaming/naming` 输出具体原因。
- 动作、谓词、角色与禁用词在规则文件中维护。`load_image` 缺少限定，`process_input_data` 只有表面结构，`get_asset_status() -> bool` 混淆状态与判断。不能靠补 `data`、`helper` 或数字修复。
- 只保留真实协议要求。示例包括 Python 特殊方法、标准日志接口、ComfyUI 注册入口、pytest 注入、已发布的 TOML 字段与异常参数。Python 固定字段按文件和完整所有者限定，协议外的局部绑定继续检查。前端区分传输键和本地别名。禁止对整个业务目录或整个类放行。
- Google Style Docstring 用英文说明职责。DOC001 检查摘要，002～004 检查 Args 内容、签名对应与重复，005～006 检查 Returns 和 Yields，007 检查结构，008 检查语言。简单转发和直接属性按实际语法裁决。测试函数用场景及断言说明意图。
- 脚本能证明结构、已知类型和明确契约。自动推断不了术语是否符合业务、换算是否正确、异常后是否可重试。这些由实现者核对调用方，用行为测试验证。不得为了通过检查添加空转包装函数。

## 本地检查

```powershell
uv run --no-sync python scripts/check_standards.py
uv run --no-sync python scripts/check_standards.py --path src/astrophoto/core --path tests/unit/core --path tests/integration/core --include-legacy
uv run --no-sync python scripts/check_standards.py --path tests --rule NAM004 --format json
uv run --no-sync python -m pytest tests/unit/standards -q
uv run --no-sync ruff check src/astrophoto src/astrophoto_software tests scripts __init__.py
pnpm -C src/frontend lint
uv run --no-sync python scripts/check_policy.py --base HEAD
```

Python 检查默认包含新建未跟踪文件。`--path` 可重复，`--rule` 接受规则族或准确编号，语法错误不被过滤。无违规返回 0，违规返回 1，参数或输入无效返回 2。调用图使用[结构分析](../../.agents/skills/code-structure-analysis/SKILL.md)。

## 首次启用与后续变更

1. Core 源码及其单元、集成测试不接受历史条目。其他文件的存量诊断按相对路径、规则、作用域、符号和诊断指纹计次。行号移动不消耗新额度，新增同名违规超出次数也会失败。首次从变更前源码与现有源码共同存在的问题建立基线，不能用最终扫描结果自动覆盖。
2. 普通任务修复新增问题，只可缩减历史条目。调整规则、检查器、受保护的工作流或扩充基线属于专门维护。新增 `noqa` 或 ESLint 禁用需具体规则及原因。
3. [策略检查](../../scripts/check_policy.py)以可信 Git 版本为准。首次引入基线和检查器时，普通本地差异检查会拒绝自我批准。CI 上通过受信事件或维护者授予的 `standards-maintenance` 标签区分维护。之后规则维护和业务修改分开提交。仓库端仍需维护者限制标签权限并将 CI 设置为必需检查。
