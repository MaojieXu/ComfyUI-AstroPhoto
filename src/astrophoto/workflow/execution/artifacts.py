"""Project task-scoped artifacts and resolve their current availability."""

import re

from ...storage.manager import fingerprint, source_stat
from ...storage.node_results import NODE_NAME, WORKFLOW_NAME, node_scope
from ...storage.paths import safe_join_workspace
from ...core.errors import StorageError
from ..canvas.schemas import valid_id


def registered_output(library, output_id):
    try:
        path = library.resolve_output(output_id)
        size = path.stat().st_size
    except OSError as exc:
        raise StorageError("OUTPUT_UNAVAILABLE") from exc
    return {"output_id": output_id, "path": str(path), "filename": path.name, "size": size}


def execution_file(storage, descriptor):
    """Pin exactly the recorded run, never resolve a newer execution head."""
    owner = storage.node_results.for_scope(descriptor["scope"])
    suffix = f'execution/data/{descriptor["run_id"]}/{descriptor["port"]}/image.fit'
    path = safe_join_workspace(owner.root, suffix)
    with storage.node_results.read_execution(path):
        info = source_stat(path)
        if descriptor["fingerprint"] != fingerprint(info):
            raise StorageError("OUTPUT_NOT_FOUND")
        with path.open("rb") as stream:
            if stream.read(8) != b"SIMPLE  ":
                raise StorageError("OUTPUT_UNAVAILABLE")
        return dict(path=str(path), size=info.st_size, filename=path.name)


def _validate_execution(item, node_id):
    if not isinstance(item, dict) or set(item) != {"scope", "run_id", "port", "filename", "fingerprint"}:
        raise StorageError("INVALID_RESPONSE", "Malformed execution artifact")
    scope = item["scope"]
    parts = scope.split("/") if isinstance(scope, str) else []
    valid = len(parts) == 2 and (
        (parts[0] == "explicit" and valid_id(parts[1])) or
        (WORKFLOW_NAME.fullmatch(parts[0]) and NODE_NAME.fullmatch(parts[1])
         and parts[1] == node_scope("job", node_id).split("/")[1])
    )
    if (not valid or item["filename"] != "image.fit"
            or not isinstance(item["port"], str) or not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", item["port"])
            or not isinstance(item["run_id"], str) or not re.fullmatch(r"run-[a-f0-9]{32}", item["run_id"])
            or not isinstance(item["fingerprint"], list) or len(item["fingerprint"]) != 5
            or not all(type(value) is int for value in item["fingerprint"])):
        raise StorageError("INVALID_RESPONSE", "Invalid execution output identity")


def task_artifacts(task_id, outputs, *, locations=None):
    if not isinstance(outputs, dict):
        return []
    result = []
    for node_id, media in outputs.items():
        if not isinstance(media, dict):
            continue
        for media_type, entries in media.items():
            if media_type in {"astrophoto_output", "astrophoto_artifacts", "astrophoto_execution"} and not isinstance(entries, list):
                raise StorageError("INVALID_RESPONSE", "ComfyUI returned invalid AstroPhoto outputs")
            if not isinstance(entries, list):
                continue
            for item in entries:
                if media_type == "astrophoto_execution":
                    _validate_execution(item, node_id)
                    artifact_id = f"{task_id}:{len(result)}"
                    if locations is not None:
                        locations[artifact_id] = item
                    result.append(dict(artifact_id=artifact_id, node_id=node_id, media_type="fits", port=item["port"]))
                    continue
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
