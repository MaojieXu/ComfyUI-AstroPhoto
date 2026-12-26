---
name: code-structure-analysis
description: 静态查看源码调用关系、消费者和 AST 非行数指标。不维护行数预算，不生成快照或报告。
---

# 代码结构分析

只读取源码并把结果输出到终端。分析授权不包含业务重构。先核对仓库根、任务范围和相关目录规则。存在 `.codegraph/` 时，按[根规则](../../../AGENTS.md#codegraph)核对动态注册等索引盲区。

命名、职责说明和调用契约检查使用 `..\..\.venv\Scripts\python.exe scripts/check_standards.py`，规则见[命名规范](../../../docs/standards/naming.md)。本 Skill 不判断名称、文档完整性、行数或词数。

## 统计范围

扫描 Git 跟踪及未忽略的新源码，跳过 `js/` 构建产物、`.artifact/`、`.agents/notes/` 和符号链接。Python 使用 AST，TypeScript 使用前端工作树中的 Compiler，Vue 解析脚本和简单模板事件。统计不执行被分析的源码，也不读取媒体文件。

口径和局限见[指标说明](references/metrics.md)。分析只输出到终端，不写入 `.artifact/code-structure/`，也不自动生成报告。

## 调用关系

```powershell
$s = '.agents/skills/code-structure-analysis/scripts'
..\..\.venv\Scripts\python.exe "$s/call_tree.py" src/astrophoto/services/media/access.py
..\..\.venv\Scripts\python.exe "$s/call_tree.py" src/astrophoto/services/media/access.py --mode project --direction up
..\..\.venv\Scripts\python.exe "$s/call_tree.py" --function read_asset --mode project --direction both --codegraph
```

- 默认 `--direction down` 查实现依赖，`up` 查直接和间接消费者，`both` 分别输出两侧并合并去重后的可达函数。
- 默认 `--mode file` 只追同文件调用。`project` 跨文件追踪已解析的项目函数。`definition` 按词法嵌套查看内部定义，只支持向下。
- `--function` 在唯一名称或完整 ID 中选择单个函数。同名时同时给出文件或完整 ID。
- `--details` 展开标准库、宿主、外部和未解析边界。加 `--codegraph` 只附对应方向的索引提示，不改变静态结果。
- 输出中的 `xN` 表示已解析调用位置数。`[cycle]` 表示递归或环路，`[reference]` 表示共享节点再次出现。
- `down` 与 `up` 分别计数。`up` 的 `project` 位置数只包含已解析反向边，不能推断动态调用覆盖率。

## 非行数指标

函数节点显示 `params`、`depth`、`children`、`named`、`fanout` 和 `calls`。文件记录还计算函数数、嵌套函数数和各指标最大值。这些值用于定位复杂结构和追踪调用影响，不设阈值。

定义树显示词法子函数。项目树显示跨文件调用。`--function` 的末尾附带 AST 外层语句块统计、重复调用名和必要性核对项。

## 判断影响

按[结构评估](references/optimization.md)区分项目调用、外部边界、注册引用和测试线索。对每个候选函数核对实际消费者、触发操作、移除后的状态变化和最小验证。动态注册、回调、协议字段和未解析调用必须另查源码，不能把未命中当成未使用。
