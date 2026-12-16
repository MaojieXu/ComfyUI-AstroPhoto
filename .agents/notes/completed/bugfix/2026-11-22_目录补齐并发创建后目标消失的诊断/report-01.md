# report-01：目录并发补齐场景的测试补充与差异核查

**请将此报告发送给 Codex 聊天 agent2。**

- 执行时间：2026-12-07
- 交接依据：[guide_prompt.md](guide_prompt.md)、[log.md](log.md)
- 结论：已确认需求 R1–R3 由新增的受控注入测试覆盖并通过；发现现行实现与历史记录的一处真实差异（创建后不再统一复查全部目录），需要用户决定处理方式，因此本 Feature 保持活动、不归档。

## 1. 实际调用链核查

- 入口：`astrophoto/storage/initializer.py:102` 的 `ensure_top_level_directories(root)`，参数为 `DEFAULT_LAYOUT.prepare(root, preserve_missing=frozenset({PurePosixPath("storage")}))`。开库路径在 `astrophoto/storage/data_root.py:286` 调用它（已初始化身份、实例锁之后、宿主锁与业务工厂之前）。
- `ensure_data_root(root)`（首建）调用 `DEFAULT_LAYOUT.prepare(root)`，无 `preserve_missing`。
- 实现：`astrophoto/storage/layout.py:80` 的 `DataRootLayout.prepare` 分三步：声明展开为 `root / relative_path`；对**全部声明路径**调用 `_directory_exists` 得到 `missing`（这一步同时完成类型校验）；按声明顺序对每个缺项调用 `_create_directory`。
- `_create_directory`（`layout.py:92`）：`mkdir()` 抛 `FileExistsError` 且复查不是目录对象时，报 `STORAGE_INITIALIZATION_FAILED`、`details={"path": str(path)}`、`from exc` 保留原始异常链；`mkdir()` 成功后立即再复查一次，路径不在时报 `INVALID_STORAGE_PATH`「Storage directory is missing」。
- `preserve_missing` 语义：只在“判断是否缺项”这一步生效。`storage` 被列为保留缺项时不会被创建，但 `prepare` 的返回值仍然包含该路径。当前调用方都不使用返回值（`ensure_top_level_directories` 返回 `None`，`ensure_data_root` 返回 `root`），因此目前没有调用方把它当作“已存在路径清单”。
- 声明顺序（`layout.py:112` 起）：`config`、`database`、`storage`、`runtime`、`runtime/locks`、`runtime/logs`；父目录均先于子目录声明，单层 `mkdir()` 成立。

## 2. 新增测试

文件：`tests/backend/test_data_root_layout.py`（沿用该文件已有的 `prepare`/`ensure_*` 测试，不新建重复用例文件）。

1. `test_prepare_reports_a_directory_that_disappears_after_concurrent_creation`
   - 注入方式：`monkeypatch` 替换 `Path.mkdir`，仅对 `root / "database"` 生效——真实创建该目录、随即 `rmdir()`，然后抛出 `FileExistsError(errno.EEXIST, ...)`，复现“预检缺失 → 并发创建又删除 → `mkdir` 报冲突”的受控时序。
   - 断言：`code == "STORAGE_INITIALIZATION_FAILED"`；消息为 `Storage directory disappeared after concurrent creation`；`details == {"path": str(root / "database")}`（精确路径）；`isinstance(__cause__, FileExistsError)`；根下只剩 `config`（先前已创建目录保留，失败后的 `storage`/`runtime` 系列缺项均未尝试）。
   - 恢复注入后再调 `ensure_top_level_directories`：`config`/`database`/`runtime` 补齐，`runtime/locks`、`runtime/logs` 存在，`storage` 仍缺失（`preserve_missing` 语义），即现场可安全重试。
2. `test_prepare_accepts_a_directory_that_another_process_already_created`
   - 注入方式同上，但保留真实目录后再抛 `FileExistsError`。
   - 断言：不报错，全部 `open` 阶段缺项补齐、`runtime/locks` 与 `runtime/logs` 存在，即另一个进程抢先正常创建时按成功处理。

未新增同义用例的理由：普通文件占位已由既有 `test_prepare_rejects_a_file_where_a_directory_belongs` 覆盖；并发时出现普通文件走的是同一个 `_directory_exists` 类型检查分支，只多一次异常上下文，未单独建例。

## 3. 测试与检查结果（实际执行）

| 命令 | 结果 |
| --- | --- |
| `uv run pytest tests/backend/test_data_root_layout.py -q` | 20 passed（改动前基线 18 passed） |
| `uv run pytest tests/backend/test_storage_init.py -q` | 78 passed |
| `uv run pytest tests/integration/test_storage_init.py -q` | 23 passed |
| `uv run ruff check tests/backend/test_data_root_layout.py` | All checks passed |
| `uv run pytest tests/packaging/test_document_navigation.py -q` | 4 passed |

生产代码未改动。

## 4. 与历史记录的差异及直接证据

历史设计（`git show HEAD:.agents/features/archive/2026-11-22-01-mcp-storage-init/03_TECH.md` 第 45 行、归档 Feature 引用的 `docs/modules/storage.md:148`「再复核实际布局」）要求补齐后统一复查目录；HEAD 版本的 `astrophoto/storage/initializer.py` 确实有末轮全量复查：

```python
def _ensure_directories(paths: tuple[Path, ...]) -> None:
    missing = [path for path in paths if not storage_directory_exists(path)]
    for path in missing:
        try:
            path.mkdir()
        except FileExistsError as exc:
            if not storage_directory_exists(path):
                raise StorageError(
                    "STORAGE_INITIALIZATION_FAILED",
                    "Storage directory disappeared after concurrent creation",
                    details={"path": str(path)},
                ) from exc
    for path in paths:
        if not storage_directory_exists(path):
            raise StorageError("INVALID_STORAGE_PATH", "Storage directory is missing", details={"path": str(path)})
```

现行 `DataRootLayout.prepare` 只有“创建前全量预检 + 每个新建目录创建后立刻复查”，没有末轮全量复查。一次性探针（临时脚本，运行后已删除，内容如下）证明缺失的正是这一步：

```python
from pathlib import Path
from astrophoto.storage.initializer import ensure_top_level_directories

root = Path(__import__("tempfile").mkdtemp()) / "data"
root.mkdir()
mkdir = Path.mkdir
target = root / "database"

def racing_mkdir(self, *args, **kwargs):
    if self != target:
        return mkdir(self, *args, **kwargs)
    removed = (root / "config").rmdir()   # 已创建的目录在后续创建期间消失
    return mkdir(self)

Path.mkdir = racing_mkdir
result = ensure_top_level_directories(root)
Path.mkdir = mkdir
print("returned:", result)
print("entries:", sorted(path.name for path in root.iterdir()))
print("config exists:", (root / "config").exists())
```

```
returned: None
entries: ['database', 'runtime']
config exists: False
```

即：`ensure_top_level_directories` 正常返回，`config` 已消失且没有任何错误。静态阅读补充：该场景下 `config` 的消失通常会被 `data_root.py:287` 随后的 `load_manifest(path)` 以 `RECOVERY_REQUIRED` 拦住；`database`、`runtime` 及子目录在 `prepare` 之后没有等价复查，只能依赖各自后续使用者首次访问时的错误。

相关但独立的观察：`mkdir()` 成功、目录随即被删除时命中 `_create_directory` 末尾的复查，报 `INVALID_STORAGE_PATH`「Storage directory is missing」；同样的“目录在创建后被并发删除”现象，因是否撞到 `FileExistsError` 而得到 `STORAGE_INITIALIZATION_FAILED`（自动重试）与 `INVALID_STORAGE_PATH`（等待用户处理）两种不同码。当前无测试覆盖前者，也未发现用户可见投诉。

## 5. 需要用户决定的事项

| 选项 | 影响 |
| --- | --- |
| A. 恢复 `prepare` 的末轮全量复查（覆盖本阶段声明路径，跳过 `preserve_missing`） | 与历史设计和 `docs/modules/storage.md` 描述一致；需决定统一报 `INVALID_STORAGE_PATH`（HEAD 行为，进入等待用户处理）还是 `STORAGE_INITIALIZATION_FAILED`（与并发消失分支一致，30 秒自动重试） |
| B. 保持现行实现，收紧 `docs/modules/storage.md:148` 的表述 | 不改代码；文档不再声称有末轮复查，保留现有下游依赖 |
| C. 维持现状且不改文档 | 记录与实现继续不一致 |

建议倾向 A 并统一使用 `STORAGE_INITIALIZATION_FAILED` + `details.path`：该窗口属于并发竞态，自动重试比要求用户处理更符合 R1 记录的语义；但这会改变 `INVALID_STORAGE_PATH` 的既有行为，需用户确认，本轮未实施。

## 6. 未覆盖范围

- 真实多进程并发、真实宿主 8188 开库：未执行；测试注入仅证明受控时序下的分支行为，不能排除其他并发窗口。
- `FileExistsError` 后目标变为普通文件、`mkdir()` 成功后目录被立即删除两个分支：未新增用例（理由见第 2 节与第 4 节）。
- `storage-recovery` 阶段（`reset.py:648`）与 `component_enable` 阶段（缓存声明）的同类竞态未单独验证。
