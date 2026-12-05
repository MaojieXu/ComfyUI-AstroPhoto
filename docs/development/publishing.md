# Extension 发行

本文负责 Extension 的版本、构件和发布流程；日常环境见[开发与验证](setup-and-testing.md)，验证责任见[测试分层](testing.md)。MCP 是 Extension 的内置组件，共用宿主 Python 和 Extension 版本，不单独发布或安装 MCP 包。

## 版本与准备

根 `pyproject.toml` 的 `project.version` 是唯一版本来源，MCP 从该文件读取版本。Tag 使用 `vX.Y.Z`，脚本接受无前导零的稳定 SemVer。更新依赖后更新 `uv.lock`，并随变更保存。

```sh
uv run python scripts/release.py sync 0.0.1
uv lock
uv run python scripts/release.py check --tag v0.0.1
pnpm -C frontend build
uv run python scripts/release.py registry
uv run python scripts/release.py artifacts --registry dist/registry.zip
```

发行前还需运行相关后端、MCP、前端和集成测试，检查目标 ComfyUI 宿主的 Python 与依赖兼容性。根项目要求 Python `>=3.12,<3.13`；FastMCP 等 MCP 运行依赖与其他 Extension 依赖一起声明，不在运行时自动安装。

## 安装与构件边界

源码 checkout 和 Registry 安装均通过 Extension 的依赖声明安装运行依赖。Registry 构件包含 `mcp/src/astrophoto_mcp/` 运行源码和产品 Skill、根入口、`nodes/`、`astrophoto/`、Siril Python 运行文件、JS/CSS、翻译、README、LICENSE 及发行元数据。`requirements.txt` 从根项目依赖生成，源码 checkout 中也保持对应的直接依赖。

`.comfyignore` 排除 MCP 测试及项目元数据、前端源码、开发工具、测试、用户数据、数据库、日志和临时文件。构建从 Git 跟踪文件及未忽略的新文件中筛选，在临时 Git index 使用 comfy-cli 的 `zip_files`，不修改用户的 Git index。`release.py` 验证必要文件、版本、依赖和排除边界；见[清单测试](../../tests/packaging/test_contents.py)。

不要在源码 checkout 根直接执行 `comfy node publish`，应发布经检查的暂存 Registry 构件。官方打包实现见 [comfy-cli file_utils](https://github.com/Comfy-Org/comfy-cli/blob/main/comfy_cli/file_utils.py)。

## CI 与发布

`release.yml` 在 `v*` Tag 上复用 CI，执行测试并生成、检查 Registry ZIP，随后在 `comfy-registry` environment 使用 `COMFY_REGISTRY_TOKEN` 发布经检查构件。不再发布独立 MCP wheel/sdist 或要求先发布 PyPI 包，也不创建 GitHub Release。已发布版本不可覆盖，失败后先确认 Registry 的实际状态再决定重试或升版。

本地清单测试覆盖 comfy-cli 打包器生成的 ZIP 及从解压构件导入源码；这不等同于真实 Manager 安装、更新、卸载或真实发布。上述流程及目标宿主依赖兼容仍需在目标环境验证。

## Siril 发行内容

Registry 包包含科学节点、Astropy/Pillow 依赖声明、共享 JS/CSS 及节点翻译；Siril 官方程序由用户独立安装。样本 FITS、处理回执、配置、Workspace 和 Cache 不进入发行构件。处理语义见[Siril 领域](../domains/siril.md)。
