# MCP：library

本页由接口清单生成，记录自动模式导出的输入和已声明输出 Schema 快照；注册或 Schema 变化时重新提取清单并生成本页。逐工具返回、调用链和错误见 [MCP 契约](contracts.md)。

## `library_list`

Search library assets by name and recorded properties. Returns paginated results.

注解：openWorldHint=False, readOnlyHint=True。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/catalog.py)（第 151 行）。

[隔离调用与结果核对](examples.md#library-list)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "asset_type": {
      "anyOf": [
        {
          "enum": [
            "subframe_collection",
            "video",
            "master_frame",
            "image_result"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "description": "Restrict results to an asset type."
    },
    "calibration_state": {
      "anyOf": [
        {
          "enum": [
            "calibrated",
            "uncalibrated",
            "unknown"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "description": "Restrict collections by calibration state."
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
      "default": null,
      "description": "Short continuation returned by this tool."
    },
    "equipment_group": {
      "anyOf": [
        {
          "description": "Display name, in the original language.",
          "maxLength": 120,
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "description": "Exact recorded equipment group name."
    },
    "filter_name": {
      "anyOf": [
        {
          "description": "Display name, in the original language.",
          "maxLength": 120,
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "description": "Exact recorded filter name."
    },
    "frame_type": {
      "anyOf": [
        {
          "enum": [
            "light",
            "dark",
            "flat",
            "bias",
            "dark_flat",
            "unknown"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "description": "Restrict subframe collections to a frame type."
    },
    "limit": {
      "description": "Maximum number of results per page.",
      "maximum": 100,
      "minimum": 1,
      "type": "integer"
    },
    "master_type": {
      "anyOf": [
        {
          "enum": [
            "light",
            "dark",
            "flat",
            "bias",
            "dark_flat",
            "unknown"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "description": "Restrict master frames to a master type."
    },
    "query": {
      "description": "Search text for the asset name.",
      "type": "string"
    },
    "sort_by": {
      "description": "Sort order for the results.",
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

## `library_get`

Get a library asset by its unique name, including recorded metadata and relationships.

注解：openWorldHint=False, readOnlyHint=True。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/catalog.py)（第 200 行）。

[隔离调用与结果核对](examples.md#library-get)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "name": {
      "description": "Display name, in the original language.",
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

## `library_list_subframes`

List registered files in a subframe collection. Capture parameters belong to the collection.

注解：openWorldHint=False, readOnlyHint=True。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/catalog.py)（第 214 行）。

[隔离调用与结果核对](examples.md#library-list-subframes)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "collection_name": {
      "description": "Display name, in the original language.",
      "maxLength": 120,
      "minLength": 1,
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
      "default": null,
      "description": "Short continuation returned by this tool."
    },
    "limit": {
      "description": "Maximum number of results per page.",
      "maximum": 100,
      "minimum": 1,
      "type": "integer"
    }
  },
  "required": [
    "collection_name"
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

## `library_inspect_folder`

List files in a server folder without reading image or video metadata.

注解：openWorldHint=False, readOnlyHint=True。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/catalog.py)（第 242 行）。

[隔离调用与结果核对](examples.md#library-inspect-folder)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "continue_with": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Short continuation returned by this tool."
    },
    "folder_path": {
      "description": "Path on the ComfyUI host.",
      "minLength": 1,
      "type": "string"
    },
    "limit": {
      "description": "Maximum number of results per page.",
      "maximum": 100,
      "minimum": 1,
      "type": "integer"
    }
  },
  "required": [
    "folder_path"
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

## `library_import`

Import one asset. Reference a collection by one folder, or copy files and folders into one managed collection.

Example: asset_type='subframe_collection', name='M31 Light',
source_paths=['D:/Astro/M31/Light'], frame_type='light'.
Paths refer to the ComfyUI host. Do not guess missing capture values.
For a collection or master without a source collection, omitted binning defaults to '1'.

注解：destructiveHint=False, openWorldHint=False。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/catalog.py)（第 264 行）。

[隔离调用与结果核对](examples.md#library-import)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "asset_type": {
      "description": "Type of the asset to import.",
      "enum": [
        "subframe_collection",
        "video",
        "master_frame",
        "image_result"
      ],
      "type": "string"
    },
    "calibration_state": {
      "anyOf": [
        {
          "enum": [
            "calibrated",
            "uncalibrated",
            "unknown"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Calibration state for a subframe collection."
    },
    "capture": {
      "anyOf": [
        {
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
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Recorded capture parameters for a collection or master frame."
    },
    "equipment": {
      "anyOf": [
        {
          "additionalProperties": false,
          "properties": {
            "equipment_group": {
              "anyOf": [
                {
                  "description": "Display name, in the original language.",
                  "maxLength": 120,
                  "minLength": 1,
                  "type": "string"
                },
                {
                  "type": "null"
                }
              ],
              "default": null
            },
            "filter_name": {
              "anyOf": [
                {
                  "description": "Display name, in the original language.",
                  "maxLength": 120,
                  "minLength": 1,
                  "type": "string"
                },
                {
                  "type": "null"
                }
              ],
              "default": null
            },
            "filter_state": {
              "enum": [
                "selected",
                "none",
                "unknown"
              ],
              "type": "string"
            }
          },
          "type": "object"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Equipment group name and the filter used for capture."
    },
    "frame_type": {
      "anyOf": [
        {
          "enum": [
            "light",
            "dark",
            "flat",
            "bias",
            "dark_flat",
            "unknown"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Frame type for a subframe collection."
    },
    "master_type": {
      "anyOf": [
        {
          "enum": [
            "light",
            "dark",
            "flat",
            "bias",
            "dark_flat",
            "unknown"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Purpose of a master frame, including calibration types."
    },
    "name": {
      "description": "Display name, in the original language.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    },
    "notes": {
      "anyOf": [
        {
          "maxLength": 4000,
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Optional user notes."
    },
    "source_collection_name": {
      "anyOf": [
        {
          "description": "Display name, in the original language.",
          "maxLength": 120,
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Optional name of the source subframe collection for a master."
    },
    "source_paths": {
      "description": "Host paths. Reference collections require one folder. Copy collections accept multiple sources. Single-file assets require one file.",
      "items": {
        "description": "Path on the ComfyUI host.",
        "minLength": 1,
        "type": "string"
      },
      "maxItems": 1000,
      "minItems": 1,
      "type": "array"
    }
  },
  "required": [
    "asset_type",
    "name",
    "source_paths"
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

## `library_import_status`

Get the progress and result of an import or subframe append.

注解：openWorldHint=False, readOnlyHint=True。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/catalog.py)（第 316 行）。

[隔离调用与结果核对](examples.md#library-import-status)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "task": {
      "description": "Short task number returned by library_import or library_add_subframes.",
      "type": "string"
    }
  },
  "required": [
    "task"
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

## `library_add_subframes`

Add files from one folder to an existing collection without changing its capture parameters.

注解：destructiveHint=False, openWorldHint=False。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/catalog.py)（第 345 行）。

[隔离调用与结果核对](examples.md#library-add-subframes)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "collection_name": {
      "description": "Display name, in the original language.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    },
    "source_paths": {
      "description": "One host folder containing the subframes to add.",
      "items": {
        "description": "Path on the ComfyUI host.",
        "minLength": 1,
        "type": "string"
      },
      "maxItems": 1000,
      "minItems": 1,
      "type": "array"
    }
  },
  "required": [
    "collection_name",
    "source_paths"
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

## `library_update`

Update explicitly supplied fields by unique asset name; omit unchanged fields.

Example: name='M31 Light', notes=null clears notes; omitting notes keeps it.
equipment=null clears equipment and filter. capture=null makes no capture changes;
use capture={'gain': null} to clear only gain.

注解：destructiveHint=False, openWorldHint=False。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/catalog.py)（第 359 行）。

[隔离调用与结果核对](examples.md#library-update)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "calibration_state": {
      "description": "Calibration state for a subframe collection.",
      "enum": [
        "calibrated",
        "uncalibrated",
        "unknown"
      ],
      "type": "string"
    },
    "capture": {
      "anyOf": [
        {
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
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Capture fields to update; null clears each individual field."
    },
    "equipment": {
      "anyOf": [
        {
          "additionalProperties": false,
          "properties": {
            "equipment_group": {
              "anyOf": [
                {
                  "description": "Display name, in the original language.",
                  "maxLength": 120,
                  "minLength": 1,
                  "type": "string"
                },
                {
                  "type": "null"
                }
              ],
              "default": null
            },
            "filter_name": {
              "anyOf": [
                {
                  "description": "Display name, in the original language.",
                  "maxLength": 120,
                  "minLength": 1,
                  "type": "string"
                },
                {
                  "type": "null"
                }
              ],
              "default": null
            },
            "filter_state": {
              "enum": [
                "selected",
                "none",
                "unknown"
              ],
              "type": "string"
            }
          },
          "type": "object"
        },
        {
          "type": "null"
        }
      ],
      "description": "Equipment and filter binding, or null to clear it."
    },
    "frame_type": {
      "description": "Frame type for a subframe collection.",
      "enum": [
        "light",
        "dark",
        "flat",
        "bias",
        "dark_flat",
        "unknown"
      ],
      "type": "string"
    },
    "master_type": {
      "description": "Purpose of a master frame.",
      "enum": [
        "light",
        "dark",
        "flat",
        "bias",
        "dark_flat",
        "unknown"
      ],
      "type": "string"
    },
    "name": {
      "description": "Display name, in the original language.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    },
    "new_name": {
      "description": "Display name, in the original language.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    },
    "notes": {
      "anyOf": [
        {
          "maxLength": 4000,
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "description": "User notes, or null to clear them."
    },
    "source_collection_name": {
      "anyOf": [
        {
          "description": "Display name, in the original language.",
          "maxLength": 120,
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "description": "Source subframe collection name, or null to clear it."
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

## `library_deletion_impact`

Inspect deletion effects; ask the user to approve associated changes before deleting.

For a single subframe specify its registered path or its unique exact filename.
Supply the returned confirmation only after the user approves the effects.

注解：openWorldHint=False, readOnlyHint=True。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/catalog.py)（第 405 行）。

[隔离调用与结果核对](examples.md#library-deletion-impact)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "file_name": {
      "anyOf": [
        {
          "description": "Exact filename; it must be unique in the collection.",
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "file_path": {
      "anyOf": [
        {
          "description": "Path on the ComfyUI host.",
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null
    },
    "name": {
      "description": "Display name, in the original language.",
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

## `library_remove`

Delete a library asset and its associations. Delete managed copies and preserve external originals.

注解：destructiveHint=True, openWorldHint=False。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/catalog.py)（第 430 行）。

[隔离调用与结果核对](examples.md#library-remove)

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
      "default": null,
      "description": "Short code from library_deletion_impact."
    },
    "confirmed": {
      "default": false,
      "description": "True only after explicit user approval of the inspected effects.",
      "type": "boolean"
    },
    "name": {
      "description": "Display name, in the original language.",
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

## `library_remove_subframe`

Remove one subframe and delete its managed copy. Preserve external originals.

注解：destructiveHint=True, openWorldHint=False。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/catalog.py)（第 448 行）。

[隔离调用与结果核对](examples.md#library-remove-subframe)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "collection_name": {
      "description": "Display name, in the original language.",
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
      "default": null,
      "description": "Short code from library_deletion_impact."
    },
    "confirmed": {
      "default": false,
      "description": "True only after explicit user approval of the inspected effects.",
      "type": "boolean"
    },
    "file_name": {
      "anyOf": [
        {
          "description": "Exact filename; it must be unique in the collection.",
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Exact unique filename within the collection, instead of file_path."
    },
    "file_path": {
      "anyOf": [
        {
          "description": "Path on the ComfyUI host.",
          "minLength": 1,
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "description": "Registered host file path returned by library_list_subframes."
    }
  },
  "required": [
    "collection_name"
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

## `library_find_calibration`

Find calibration masters and report recorded differences and unknown values without excluding them.

注解：openWorldHint=False, readOnlyHint=True。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/catalog.py)（第 472 行）。

[隔离调用与结果核对](examples.md#library-find-calibration)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "collection_name": {
      "description": "Display name, in the original language.",
      "maxLength": 120,
      "minLength": 1,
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
      "default": null,
      "description": "Short continuation returned by this tool."
    },
    "limit": {
      "description": "Maximum number of results per page.",
      "maximum": 100,
      "minimum": 1,
      "type": "integer"
    },
    "master_type": {
      "anyOf": [
        {
          "enum": [
            "dark",
            "bias",
            "flat",
            "dark_flat"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "description": "Optional calibration master type."
    },
    "query": {
      "description": "Search text for the master name.",
      "type": "string"
    },
    "sort_by": {
      "description": "Sort order for the results.",
      "enum": [
        "name_asc",
        "name_desc",
        "created_desc",
        "updated_desc"
      ],
      "type": "string"
    }
  },
  "required": [
    "collection_name"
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

## `library_bind_calibration`

Bind calibration masters by name. Differences do not block binding; multiple masters of one type are allowed and existing bindings are retained.

注解：destructiveHint=False, openWorldHint=False。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/catalog.py)（第 507 行）。

[隔离调用与结果核对](examples.md#library-bind-calibration)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "collection_name": {
      "description": "Display name, in the original language.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    },
    "master_names": {
      "description": "Unique names of calibration master frames to bind.",
      "items": {
        "description": "Display name, in the original language.",
        "maxLength": 120,
        "minLength": 1,
        "type": "string"
      },
      "maxItems": 100,
      "minItems": 1,
      "type": "array"
    }
  },
  "required": [
    "collection_name",
    "master_names"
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

## `library_unbind_calibration`

Remove a calibration binding while keeping both assets and their physical files.

注解：destructiveHint=True, openWorldHint=False。

实现：[源码](../../../mcp/src/astrophoto_mcp/tools/catalog.py)（第 524 行）。

[隔离调用与结果核对](examples.md#library-unbind-calibration)

输入 Schema：

```json
{
  "additionalProperties": false,
  "properties": {
    "collection_name": {
      "description": "Display name, in the original language.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    },
    "master_name": {
      "description": "Display name, in the original language.",
      "maxLength": 120,
      "minLength": 1,
      "type": "string"
    }
  },
  "required": [
    "collection_name",
    "master_name"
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
