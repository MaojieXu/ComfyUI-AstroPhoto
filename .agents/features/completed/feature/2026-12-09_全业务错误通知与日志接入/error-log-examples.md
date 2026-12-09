# 错误与日志接入示例

本页按 [Feature 需求](log.md#当前需求) 和[日志写入标准](../../../../../docs/modules/diagnostics.md#日志写入标准)解释代码接入。示例展示已有接口的用法。原详表的事件名、属性扩展和归并存储机制仍须在实现中登记和验收。

| 审查中发现的歧义 | 统一口径 |
| --- | --- |
| 所有错误分支接入是否等于逐次写入 | 每个分支提供恢复判断所需的事实。按 R6 决定记主故障、关联已有事件或归并重复轮询。同一故障可经多个层传递。 |
| 普通读、慢读取和成功轮询怎么区分 | 主动普通读取按失败、超时、慢查询（默认 ≥ 1 秒）和明确审计判定。自动轮询成功无变化保持静默。既有 `quiet` 是部分路由的现行机制，不能作为新规则已经全量落地的证据。 |
| 谁知道原因，谁实际写入 | 在知道业务事实的地方附上 `FailureEvidence`；同步 HTTP 和 Core 节点可由现有共享出口写入。只有自己持有独立结果的入口才单独记录主故障。 |
| 通知和主故障是否重复 | 实际呈现的独立通知有自己的记录和生命周期，关联真实编号。同一通知重新渲染不产生新记录，MCP 近期主故障搜索也不把通知算成新故障。 |
| 事件编号能否证明已入库 | `record()` 返回编号表示写入链路接收，请求或运行编号仍应保留。只有查询到记录才证明它当时可查；诊断不可用时显示并复制原业务证据。 |

## 示例一：领域代码抛出带证据的错误

以下片段放在「提取文件」已经确认有已选文件缺失的分支。缺失数量来自检查结果，诊断证据中不放文件名或本地路径。

```python
from astrophoto.core.errors import FailureEvidence, StorageError


def report_missing_selection(missing_count: int) -> None:
    if missing_count:
        raise StorageError(
            "SOURCE_NOT_FOUND",
            f"{missing_count} selected file(s) are no longer in the folder",
            diagnostic=FailureEvidence(
                "resolve_selection",
                "selected_files_missing",
                {"missing_count": missing_count},
            ),
        )
```

提取文件节点现有的宿主错误格式把阶段、原因码和数量直接送到前端。例如 `AstroPhoto/SOURCE_NOT_FOUND: [extract:resolve_selection/selected_files_missing/1] …`。前端用本地词条显示并复制「有 1 个已选文件已不在输入目录」，关联编号取自本次宿主执行回执。其他 HTTP 或任务入口应沿各自响应契约传递安全字段，具体字段以相应接口的实施为准。

## 示例二：由负责结果的入口写主故障

下面是已有 Core 节点包装层的精简示例。前一段业务代码只抛出错误，因此包装层负责写 SQLite。当前节点包装已经做这件事，在节点分支重复调用会产生第二条主故障。只有在宿主实际提供相应 ID 时才传这些字段。

```python
from astrophoto.core.errors import StorageError
from astrophoto.system import runlog


def record_extract_failure(
    error: StorageError,
    *,
    prompt_id: str | None,
    node_id: str | None,
    elapsed_ms: float,
) -> str | None:
    evidence = error.diagnostic
    if evidence is None:
        raise ValueError("This example requires the evidence provided by Extract Files")
    return runlog.record(
        "node.execute",
        "finished",
        outcome="failed",
        source="host.node",
        stage=evidence.stage,
        reason_code=evidence.reason_code,
        error_code=error.code,
        failure_role="primary",
        duration_ms=elapsed_ms,
        node_type="AstroPhotoExtractFiles",
        prompt_id=prompt_id,
        node_id=node_id,
        attrs=evidence.observed,
    )
```

这里的 `ValueError` 只用于约束示例输入。真实包装层遇到没有领域证据的异常，会保留能确认的执行阶段、异常类型和可用编号。诊断写入没有返回事件号时仍返回原业务失败。同步 HTTP 的对应入口是 `api/dispatch.py::handler.respond`。它已负责写主故障，但目前只写方法、路由和状态属性。适配时校验并投影该类事件允许的领域属性，同时让响应承载前端显示与复制所需的安全证据。

## 示例三：成功读取的写入判定

下面只演示 R6 对主动普通只读查询成功终态的判定。失败、超时及后台轮询交由各自分支处理。明确审计与慢查询同时成立时仍只写一条。

```python
from astrophoto.system import runlog


def record_successful_read(method, route, status, elapsed_ms, *, audited=False, threshold_ms=1000):
    if not audited and elapsed_ms < threshold_ms:
        return
    attrs = {"method": method, "route": route, "http_status": status}
    if elapsed_ms >= threshold_ms:
        attrs["threshold_ms"] = threshold_ms
    runlog.record(
        "http.request",
        "finished",
        outcome="succeeded",
        source="host.api",
        duration_ms=elapsed_ms,
        attrs=attrs,
    )
```

此例应运行在共享请求关联上下文内，`route` 使用已登记的路由模板。实施时将判定并入现有 HTTP 观察层，避免并行写入。对后台轮询，S7 验证首次写入、重复归并、恢复另记；当前注册表尚未给出通用归并与恢复接口，本页不提供尚不可运行的调用。
