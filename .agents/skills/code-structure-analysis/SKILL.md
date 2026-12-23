---
name: code-structure-analysis
description: 统计源码与函数长度、调用树、跨文件依赖、历史增量及轮转重构候选。实施前后执行 Fast，模块治理用 Standard，全项目治理用 Deep。
---

# 代码结构分析

只执行静态统计和写入本地分析结果。分析授权不包含业务重构。先核对根目录、工作树、任务范围及相关目录规则。存在索引时按[根规则](../../../AGENTS.md#codegraph)先定位源码。

## 选择范围

在项目根目录使用 PowerShell。按需运行以下入口，失败先检查错误，禁止将旧快照作为新结果。连续任务由主 Chat 管理同一组快照，避免并发覆盖。

```powershell
$s = '.agents/skills/code-structure-analysis/scripts'
$o = '.artifact/code-structure'
```

### Fast

首次源码编辑前记录起点，接续任务保留起点。实施后刷新并核对全部候选，终端只预览前三个，完整清单见 `$o/reports/fast.md`。按[源码规模与职责](../../../docs/development.md#源码规模与职责)处理，修正后重跑后两条命令。

```powershell
uv run --no-sync python "$s/inventory.py" --before
# Edit authorized source, then run both commands.
uv run --no-sync python "$s/inventory.py" --against "$o/before.json"
uv run --no-sync python "$s/rotation.py" --fast --check
```

若无法恢复改动前起点，改用 Standard 覆盖所有受影响路径，说明无法归属的增量。不得重置起点消除告警。Fast 全仓解析，按文件差异与符号内容定位改动。

### Standard 与 Deep

先刷新一次，当前快照有效时直接复用。按任务选一条排名命令。Standard 指定路径，Deep 覆盖全仓。只做盘点用 `--baseline`，输出 `$o/baselines/<stamp>/` 下的汇总和完整排名，不读取或更新轮转决定。获准轮转才按每轮默认 3 个未处理文件逐项评估。

```powershell
uv run --no-sync python "$s/inventory.py"
uv run --no-sync python "$s/rotation.py" --baseline
uv run --no-sync python "$s/rotation.py" src/astrophoto/services
uv run --no-sync python "$s/rotation.py"
```

### 从文件下钻

```powershell
$f = 'src/astrophoto/services/nodes/preview/trials.py'
uv run --no-sync python "$s/call_tree.py" $f --mode definition
uv run --no-sync python "$s/call_tree.py" $f
uv run --no-sync python "$s/call_tree.py" $f --mode project --function compare_parameters --codegraph
uv run --no-sync python "$s/call_tree.py" --function _trusted_executable --mode project --direction both --codegraph
```

定义树看嵌套职责，文件树看内部依赖，项目树追跨文件影响。检查 [统计口径](references/metrics.md)，对动态调用读注册表、调用方与测试，不能从静态图直接判死代码。

函数名唯一时可省略路径。默认 `--direction down` 查实现依赖，`up` 查消费者，`both` 分开查两侧并合并去重。只运行所选方向。定义树只支持向下。默认折叠标准库、宿主和第三方调用，`--details` 显示原调用位置。完整报告保存在 `reports/call-tree-方向.md`。单函数输出语句块、重复调用名与必要性检查项。

先读首行说明，再核对调用点与实现。缺失时从源码说明意图，有疑问标注未知。分析时不自动补注释。短函数先查消费者和实际实现，按[必要性评估](references/optimization.md#函数必要性评估)给结论。

### 结论与核销

按[优化顺序](references/optimization.md)解释每一项。每个文件一条理由覆盖该文件全部发现。使用同一范围和轮次，Fast 保留 `--fast`。以下变量由当前结论填充。

```powershell
uv run --no-sync python "$s/rotation.py" --fast --decide $f --status $decision --reason $reason
uv run --no-sync python "$s/rotation.py" --fast --check
```

`reviewed` 已评估，`planned` 留待后续，`optimized` 已验证，`retained` 有依据保留，`recheck` 未结。Fast 中仍有超限或必填说明缺口时，只接受写清具体依据的 `retained` 例外，行数增长单独评估。修正后无发现时用差异报告核对。

`--check` 返回 1 且显示 REVIEW_REQUIRED 时继续补齐评估。其他异常或解析失败先解决，无法解决时明确缺口。交付简述范围、快照、增量、保留理由和未结项。
