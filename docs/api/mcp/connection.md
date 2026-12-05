# MCP：connection

本页由接口清单生成，记录本机服务导出的输入和已声明输出 Schema 快照；注册或 Schema 变化时重新提取清单并生成本页。逐工具返回、调用链和错误见 [MCP 契约](contracts.md)。

## `version`

Return the installed MCP package version (not the remote extension version).

注解：未声明。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/status.py)（第 18 行）。

[隔离调用与结果核对](examples.md#version)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {},
  "type": "object"
}
```

输出 Schema（仅包含已声明部分）：

```json
{
  "additionalProperties": {
    "type": "string"
  },
  "title": "versionDictOutput",
  "type": "object"
}
```

## `connection_status`

Report the status of this MCP service’s bound ComfyUI host.

注解：未声明。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/status.py)（第 23 行）。

[隔离调用与结果核对](examples.md#connection-status)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {},
  "type": "object"
}
```

输出 Schema（仅包含已声明部分）：

```json
{
  "additionalProperties": true,
  "type": "object"
}
```
