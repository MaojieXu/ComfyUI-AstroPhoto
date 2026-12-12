"""Project task-scoped artifacts and resolve their current availability."""

from ...core.errors import StorageError
from ..canvas.schemas import valid_id


def registered_output(library, output_id):
    try:
        path = library.resolve_output(output_id)
        size = path.stat().st_size
    except OSError as exc:
        raise StorageError("OUTPUT_UNAVAILABLE") from exc
    return {"output_id": output_id, "path": str(path), "filename": path.name, "size": size}


def task_artifacts(task_id, outputs):
    if not isinstance(outputs, dict):
        return []
    result = []
    for node_id, media in outputs.items():
        if not isinstance(media, dict):
            continue
        for media_type, entries in media.items():
            if media_type in {"astrophoto_output", "astrophoto_artifacts"} and not isinstance(entries, list):
                raise StorageError("INVALID_RESPONSE", "ComfyUI returned invalid AstroPhoto outputs")
            if not isinstance(entries, list):
                continue
            for item in entries:
                if media_type == "astrophoto_output":
                    if not valid_id(item):
                        raise StorageError("INVALID_RESPONSE", "ComfyUI returned an invalid AstroPhoto output")
                    result.append({"artifact_id": f"{task_id}:{len(result)}", "node_id": node_id,
                                   "media_type": "fits", "output_id": item})
                    continue
                if media_type == "astrophoto_artifacts":
                    if not isinstance(item, dict):
                        raise StorageError("INVALID_RESPONSE", "ComfyUI returned an invalid AstroPhoto artifact")
                    if (not valid_id(item.get("output_id")) or not isinstance(item.get("media_type"), str)
                            or type(item.get("cleanup_pending")) is not bool):
                        raise StorageError("INVALID_RESPONSE", "ComfyUI returned an invalid AstroPhoto artifact")
                    result.append({"artifact_id": f"{task_id}:{len(result)}", "node_id": node_id,
                                   "media_type": item["media_type"], "output_id": item["output_id"],
                                   "cleanup_pending": item["cleanup_pending"]})
                    continue
                if not isinstance(item, dict):
                    continue
                filename, folder, file_type = (item.get("filename"), item.get("subfolder", ""), item.get("type"))
                if (not isinstance(filename, str) or not filename or filename in {".", ".."}
                        or any(char in filename for char in "/\\:\x00") or not isinstance(folder, str)
                        or any(part in {".", ".."} for part in folder.split("/"))
                        or any(char in folder for char in "\\:\x00") or folder.startswith("/")
                        or file_type not in ("output", "temp")):
                    continue
                result.append({"artifact_id": f"{task_id}:{len(result)}", "node_id": node_id,
                               "media_type": media_type, "filename": filename, "subfolder": folder, "type": file_type})
    return result
