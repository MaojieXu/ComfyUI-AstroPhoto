# MCP：equipment

本页由接口清单生成，记录本机服务导出的输入和已声明输出 Schema 快照；注册或 Schema 变化时重新提取清单并生成本页。逐工具返回、调用链和错误见 [MCP 契约](contracts.md)。

## `equipment_list`

Search equipment by name or product name. Filter by type and archive status, then sort and paginate.

注解：openWorldHint=False, readOnlyHint=True。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/equipment.py)（第 133 行）。

[隔离调用与结果核对](examples.md#equipment-list)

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
    "equipment_type": {
      "anyOf": [
        {
          "description": "camera: main camera; primary_optics: telescope or lens; optical_accessory: main optical-path accessory; filter: imaging filter; other: other equipment or software.",
          "enum": [
            "camera",
            "primary_optics",
            "optical_accessory",
            "filter",
            "other"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ]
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

## `equipment_get`

Get one equipment item and equipment group references by its unique name.

注解：openWorldHint=False, readOnlyHint=True。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/equipment.py)（第 153 行）。

[隔离调用与结果核对](examples.md#equipment-get)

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

## `equipment_preset_list`

List saved capture presets for the named camera.

注解：openWorldHint=False, readOnlyHint=True。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/equipment.py)（第 184 行）。

[隔离调用与结果核对](examples.md#equipment-preset-list)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "camera": {
      "description": "Unique equipment or equipment group name.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    }
  },
  "required": [
    "camera"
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

## `equipment_deletion_impact`

Inspect device deletion effects; obtain explicit user approval before using its confirmation.

注解：openWorldHint=False, readOnlyHint=True。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/equipment.py)（第 192 行）。

[隔离调用与结果核对](examples.md#equipment-deletion-impact)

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

## `equipment_preset_deletion_impact`

Inspect preset deletion effects before requesting user approval.

注解：openWorldHint=False, readOnlyHint=True。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/equipment.py)（第 202 行）。

[隔离调用与结果核对](examples.md#equipment-preset-deletion-impact)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "camera": {
      "description": "Unique equipment or equipment group name.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    },
    "preset_id": {
      "maxLength": 36,
      "minLength": 36,
      "type": "string"
    }
  },
  "required": [
    "camera",
    "preset_id"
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

## `equipment_preset_create`

Save capture parameters for a camera; created=false means the backend found a matching preset.

注解：destructiveHint=False, openWorldHint=False。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/equipment.py)（第 209 行）。

[隔离调用与结果核对](examples.md#equipment-preset-create)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "camera": {
      "description": "Unique equipment or equipment group name.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    },
    "parameters": {
      "additionalProperties": false,
      "properties": {
        "binning": {
          "anyOf": [
            {
              "maxLength": 256,
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "exposure_seconds": {
          "anyOf": [
            {
              "minimum": 0,
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "gain": {
          "anyOf": [
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "iso": {
          "anyOf": [
            {
              "minimum": 0,
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "offset": {
          "anyOf": [
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "readout_mode": {
          "anyOf": [
            {
              "maxLength": 256,
              "minLength": 1,
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "temperature_c": {
          "anyOf": [
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null,
          "description": "Recorded temperature in degrees Celsius."
        }
      },
      "type": "object"
    }
  },
  "required": [
    "camera",
    "parameters"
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

## `equipment_preset_delete`

Delete a preset after inspecting its impact and obtaining explicit user approval.

注解：destructiveHint=True, idempotentHint=False, openWorldHint=False。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/equipment.py)（第 217 行）。

[隔离调用与结果核对](examples.md#equipment-preset-delete)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "camera": {
      "description": "Unique equipment or equipment group name.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    },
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
    "preset_id": {
      "maxLength": 36,
      "minLength": 36,
      "type": "string"
    }
  },
  "required": [
    "camera",
    "preset_id"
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

## `equipment_create`

Register equipment. name identifies this instance; product_name is the model and can be shared.

Example: equipment_type=camera, name=Main camera, product_name=ASI2600MM.

注解：destructiveHint=False, openWorldHint=False。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/equipment.py)（第 223 行）。

[隔离调用与结果核对](examples.md#equipment-create)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "equipment_type": {
      "description": "camera: main camera; primary_optics: telescope or lens; optical_accessory: main optical-path accessory; filter: imaging filter; other: other equipment or software.",
      "enum": [
        "camera",
        "primary_optics",
        "optical_accessory",
        "filter",
        "other"
      ],
      "type": "string"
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
    "product_name": {
      "description": "Product name or model; may be shared by multiple equipment items.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    },
    "technical_fields": {
      "anyOf": [
        {
          "additionalProperties": false,
          "description": "Optional equipment specifications; null clears a field on update.",
          "properties": {
            "accessory_type": {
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
            "aperture_mm": {
              "anyOf": [
                {
                  "type": "number"
                },
                {
                  "type": "null"
                }
              ],
              "default": null
            },
            "back_focus_mm": {
              "anyOf": [
                {
                  "type": "number"
                },
                {
                  "type": "null"
                }
              ],
              "default": null
            },
            "bandwidth_nm": {
              "anyOf": [
                {
                  "type": "number"
                },
                {
                  "type": "null"
                }
              ],
              "default": null
            },
            "center_wavelength_nm": {
              "anyOf": [
                {
                  "type": "number"
                },
                {
                  "type": "null"
                }
              ],
              "default": null
            },
            "filter_size": {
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
            "filter_type": {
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
            "focal_length_mm": {
              "anyOf": [
                {
                  "type": "number"
                },
                {
                  "type": "null"
                }
              ],
              "default": null
            },
            "magnification": {
              "anyOf": [
                {
                  "type": "number"
                },
                {
                  "type": "null"
                }
              ],
              "default": null
            },
            "pixel_size_um": {
              "anyOf": [
                {
                  "type": "number"
                },
                {
                  "type": "null"
                }
              ],
              "default": null
            },
            "resolution_height_px": {
              "anyOf": [
                {
                  "type": "integer"
                },
                {
                  "type": "null"
                }
              ],
              "default": null
            },
            "resolution_width_px": {
              "anyOf": [
                {
                  "type": "integer"
                },
                {
                  "type": "null"
                }
              ],
              "default": null
            },
            "sensor_color": {
              "anyOf": [
                {
                  "enum": [
                    "color",
                    "mono"
                  ],
                  "type": "string"
                },
                {
                  "type": "null"
                }
              ],
              "default": null
            },
            "sensor_height_mm": {
              "anyOf": [
                {
                  "type": "number"
                },
                {
                  "type": "null"
                }
              ],
              "default": null
            },
            "sensor_model": {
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
            "sensor_width_mm": {
              "anyOf": [
                {
                  "type": "number"
                },
                {
                  "type": "null"
                }
              ],
              "default": null
            }
          },
          "type": "object"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    }
  },
  "required": [
    "equipment_type",
    "name",
    "product_name"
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

## `equipment_update`

Update an equipment instance by its exact current name.

new_name is its new instance name, not the product model. Omit fields to keep them;
pass null for notes only when the user explicitly asks to clear notes.
Returns changed and cleared visible fields.

注解：destructiveHint=False, openWorldHint=False。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/equipment.py)（第 234 行）。

[隔离调用与结果核对](examples.md#equipment-update)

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
    "product_name": {
      "description": "Product name or model; may be shared by multiple equipment items.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    },
    "technical_fields": {
      "additionalProperties": false,
      "description": "Optional equipment specifications; null clears a field on update.",
      "properties": {
        "accessory_type": {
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
        "aperture_mm": {
          "anyOf": [
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "back_focus_mm": {
          "anyOf": [
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "bandwidth_nm": {
          "anyOf": [
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "center_wavelength_nm": {
          "anyOf": [
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "filter_size": {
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
        "filter_type": {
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
        "focal_length_mm": {
          "anyOf": [
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "magnification": {
          "anyOf": [
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "pixel_size_um": {
          "anyOf": [
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "resolution_height_px": {
          "anyOf": [
            {
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "resolution_width_px": {
          "anyOf": [
            {
              "type": "integer"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "sensor_color": {
          "anyOf": [
            {
              "enum": [
                "color",
                "mono"
              ],
              "type": "string"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "sensor_height_mm": {
          "anyOf": [
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        },
        "sensor_model": {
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
        "sensor_width_mm": {
          "anyOf": [
            {
              "type": "number"
            },
            {
              "type": "null"
            }
          ],
          "default": null
        }
      },
      "type": "object"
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

## `equipment_set_archived`

Archive or restore an equipment item by exact name; archived=true archives, false restores.

注解：destructiveHint=False, openWorldHint=False。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/equipment.py)（第 255 行）。

[隔离调用与结果核对](examples.md#equipment-set-archived)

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

## `equipment_delete`

Delete equipment after impact inspection and explicit user approval.

注解：destructiveHint=True, idempotentHint=False, openWorldHint=False。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/equipment.py)（第 308 行）。

[隔离调用与结果核对](examples.md#equipment-delete)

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
