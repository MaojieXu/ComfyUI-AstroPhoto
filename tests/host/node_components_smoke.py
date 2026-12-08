"""Run the average declaration through the installed ComfyUI prompt executor."""

import asyncio
import importlib
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


async def exercise() -> None:
    import execution
    import folder_paths
    import nodes
    from PIL import Image
    from server import PromptServer

    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root.parent))
    components = importlib.import_module(f"{root.name}.astrophoto.workflow.node_definition")

    def average_images(a, b, c):
        return (a + b + c) / 3

    declaration = components.NodeDefinition(
        node_id="AstroPhotoAverageImages",
        inputs=tuple(components.Input(name, "IMAGE") for name in ("a", "b", "c")),
        outputs=(components.Output("image", "IMAGE"),),
        backend=average_images,
        preview=components.Preview.output("image"),
    )
    nodes.NODE_CLASS_MAPPINGS[declaration.node_id] = declaration.load()
    prompt = {
        str(index): {"class_type": "EmptyImage", "inputs": {
            "width": 64, "height": 64, "batch_size": 1, "color": color,
        }}
        for index, color in enumerate((0xFF0000, 0x00FF00, 0x0000FF), start=1)
    }
    prompt["4"] = {"class_type": declaration.node_id, "inputs": {"a": ["1", 0], "b": ["2", 0], "c": ["3", 0]}}
    with TemporaryDirectory() as temp:
        folder_paths.set_user_directory(temp)
        folder_paths.set_temp_directory(temp)
        asset_manager = execution.NoAssets(execution.args)
        host = PromptServer(asyncio.get_running_loop(), asset_manager)
        executor = execution.PromptExecutor(host, cache_type=execution.CacheType.CLASSIC,
                                            cache_args={"ram": 0, "ram_inactive": 0}, asset_manager=asset_manager)
        valid, error, outputs, errors = await execution.validate_prompt("average-smoke", prompt, None)
        assert valid, (error, errors)
        await executor.execute_async(prompt, "average-smoke", execute_outputs=outputs)
        assert executor.success, executor.status_messages
        file, = executor.history_result["outputs"]["4"]["astrophoto_preview_images"]
        assert file["type"] == "temp"
        with Image.open(Path(temp, file["subfolder"], file["filename"])) as preview:
            assert preview.size == (64, 64)
            assert preview.getpixel((0, 0)) == (85, 85, 85)
    print("ComfyUI executed the connected average node and published its 64x64 RGB preview.")


if __name__ == "__main__":
    import comfy.options

    comfy.options.enable_args_parsing()
    asyncio.run(exercise())
