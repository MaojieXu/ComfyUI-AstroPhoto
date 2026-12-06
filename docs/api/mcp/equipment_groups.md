# MCP：equipment_groups

本页由接口清单生成，记录本机服务导出的输入和已声明输出 Schema 快照；注册或 Schema 变化时重新提取清单并生成本页。逐工具返回、调用链和错误见 [MCP 契约](contracts.md)。

## `optical_train_list`

Search equipment groups by group or member name, with archive filter, sorting and pagination.

注解：openWorldHint=False, readOnlyHint=True。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/equipment_groups.py)（第 14 行）。

[隔离调用与结果核对](examples.md#optical-train-list)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "archive_filter": {
      "description": "active: not archived; archived: archived only; all: both.",
      "enum": [
        "active",
        "archived",
        "all"
      ],
      "type": "string"
    },
    "continue_with": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "limit": {
      "description": "Maximum number of results per page.",
      "maximum": 100,
      "minimum": 1,
      "type": "integer"
    },
    "query": {
      "description": "Case-insensitive substring search.",
      "maxLength": 120,
      "type": "string"
    },
    "sort_by": {
      "description": "name_asc/name_desc: name order; created_desc/updated_desc: newest first.",
      "enum": [
        "name_asc",
        "name_desc",
        "created_desc",
        "updated_desc"
      ],
      "type": "string"
    }
  },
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

## `optical_train_get`

Get an equipment group and its members by unique name.

注解：openWorldHint=False, readOnlyHint=True。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/equipment_groups.py)（第 21 行）。

[隔离调用与结果核对](examples.md#optical-train-get)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "include_archived": {
      "default": false,
      "type": "boolean"
    },
    "name": {
      "description": "Unique equipment or equipment group name.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    }
  },
  "required": [
    "name"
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

## `optical_train_deletion_impact`

Inspect equipment group deletion effects before requesting user approval.

注解：openWorldHint=False, readOnlyHint=True。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/equipment_groups.py)（第 26 行）。

[隔离调用与结果核对](examples.md#optical-train-deletion-impact)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "name": {
      "description": "Unique equipment or equipment group name.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    }
  },
  "required": [
    "name"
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

## `optical_train_create`

Create a group using exact existing equipment instance names.

Camera, primary optics and accessory are single names; filters and other are lists,
e.g. filters=[Ha filter, OIII filter]. Each member must have the appropriate type.

注解：destructiveHint=False, openWorldHint=False。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/equipment_groups.py)（第 31 行）。

[隔离调用与结果核对](examples.md#optical-train-create)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "accessory": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "camera": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "filters": {
      "default": [],
      "items": {
        "type": "string"
      },
      "type": "array"
    },
    "name": {
      "description": "Unique equipment or equipment group name.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    },
    "notes": {
      "anyOf": [
        {
          "maxLength": 4000,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Optional notes; null clears notes on update."
    },
    "other": {
      "default": [],
      "items": {
        "type": "string"
      },
      "type": "array"
    },
    "primary_optics": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    }
  },
  "required": [
    "name"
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

## `optical_train_update`

Update a group by exact current name. Omitted fields are unchanged; null clears
notes or a single member; [] clears a list. Never supply empty values unless requested.
Returns changed and cleared visible fields.

注解：destructiveHint=False, openWorldHint=False。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/equipment_groups.py)（第 44 行）。

[隔离调用与结果核对](examples.md#optical-train-update)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "accessory": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ]
    },
    "camera": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ]
    },
    "filters": {
      "items": {
        "type": "string"
      },
      "type": "array"
    },
    "name": {
      "description": "Unique equipment or equipment group name.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    },
    "new_name": {
      "description": "Unique equipment or equipment group name.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    },
    "notes": {
      "anyOf": [
        {
          "maxLength": 4000,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "description": "Optional notes; null clears notes on update."
    },
    "other": {
      "items": {
        "type": "string"
      },
      "type": "array"
    },
    "primary_optics": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ]
    }
  },
  "required": [
    "name"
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

## `optical_train_set_archived`

Archive or restore an equipment group by exact name; archived=true archives, false restores.

注解：destructiveHint=False, openWorldHint=False。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/equipment_groups.py)（第 57 行）。

[隔离调用与结果核对](examples.md#optical-train-set-archived)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "archived": {
      "type": "boolean"
    },
    "name": {
      "description": "Unique equipment or equipment group name.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    }
  },
  "required": [
    "name",
    "archived"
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

## `optical_train_delete`

Delete a group after impact inspection and explicit user approval.

注解：destructiveHint=True, idempotentHint=False, openWorldHint=False。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/equipment_groups.py)（第 62 行）。

[隔离调用与结果核对](examples.md#optical-train-delete)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "confirmation": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "confirmed": {
      "default": false,
      "type": "boolean"
    },
    "name": {
      "description": "Unique equipment or equipment group name.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    }
  },
  "required": [
    "name"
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
