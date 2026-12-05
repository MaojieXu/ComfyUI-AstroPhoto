# MCP：node

本页由接口清单生成，记录本机服务导出的输入和已声明输出 Schema 快照；注册或 Schema 变化时重新提取清单并生成本页。逐工具返回、调用链和错误见 [MCP 契约](contracts.md)。

## `node_inspect`

Read current parameters, available input reference, and any verified current result.

注解：openWorldHint=False, readOnlyHint=True。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/node_tuning.py)（第 15 行）。

[隔离调用与结果核对](examples.md#node-inspect)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "node_id": {
      "minimum": 0,
      "type": "integer"
    },
    "session_id": {
      "format": "uuid",
      "type": "string"
    },
    "target_id": {
      "format": "uuid",
      "type": "string"
    }
  },
  "required": [
    "session_id",
    "target_id",
    "node_id"
  ],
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

## `node_compare`

Compare the node input with its latest completed result.

注解：openWorldHint=False, readOnlyHint=True。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/node_tuning.py)（第 20 行）。

[隔离调用与结果核对](examples.md#node-compare)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "input_ref": {
      "format": "uuid",
      "type": "string"
    },
    "node_id": {
      "minimum": 0,
      "type": "integer"
    },
    "session_id": {
      "format": "uuid",
      "type": "string"
    },
    "target_id": {
      "format": "uuid",
      "type": "string"
    },
    "view": {
      "default": "full",
      "enum": [
        "full",
        "center",
        "tl",
        "tr",
        "bl",
        "br"
      ],
      "type": "string"
    }
  },
  "required": [
    "session_id",
    "target_id",
    "node_id",
    "input_ref"
  ],
  "type": "object"
}
```
