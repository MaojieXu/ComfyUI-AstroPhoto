"""Run both TestBundle graphs with ComfyUI's CPU executor in a disposable data root."""

import asyncio
import json
from dataclasses import replace
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


async def exercise(temp: Path) -> None:
    """Use the installed native executor, including validation and prompt lease callbacks."""
    import execution
    import folder_paths
    import nodes
    import numpy as np
    from astropy.io import fits
    from comfy_api.latest import ComfyAPI
    from server import PromptServer

    from astrophoto.core.config import load_config
    from astrophoto.host.bootstrap import bootstrap, initialize_storage_runtime
    from astrophoto.host.extension import AstroPhotoExtension
    from astrophoto.system.startup_log import StartupLog
    from astrophoto.workflow.results import prompt_result_cache_provider
    from astrophoto_software.test.bundle import TestBundle

    folder_paths.set_user_directory(str(temp / "user"))
    folder_paths.set_temp_directory(str(temp / "tmp"))
    folder_paths.set_output_directory(str(temp / "output"))
    assets = execution.NoAssets(execution.args)
    server = PromptServer(asyncio.get_running_loop(), assets)
    extension = AstroPhotoExtension(node_bundles=(TestBundle,))
    runtime = bootstrap(lambda: True, config=replace(load_config(), data_home=temp / "data"), coordinate=False)
    runtime.trusted_local = True
    runtime.startup_log = StartupLog(temp / "logs", runtime.runtime_instance_id)
    runtime.runlog.start(runtime.startup_log)
    initialize_storage_runtime(runtime)
    extension._bind_runtime(runtime)
    caching = ComfyAPI().caching
    provider = prompt_result_cache_provider(caching.CacheProvider)
    await caching.register_provider(provider)
    try:
        for node in await extension.get_node_list():
            nodes.NODE_CLASS_MAPPINGS[node.define_schema().node_id] = node
        executor = execution.PromptExecutor(server, cache_type=execution.CacheType.CLASSIC,
                                             cache_args={"ram": 0, "ram_inactive": 0}, asset_manager=assets)
        source = temp / "frames"
        source.mkdir()
        x = np.array([[1, 2], [3, 4]], dtype="float32")
        fits.writeto(source / "a.fit", x)
        fits.writeto(source / "b.fit", 3 * x)
        original = {p.name: p.read_bytes() for p in source.iterdir()}
        for name, graph, end, scale in graphs(source):
            valid, error, outputs, errors = await execution.validate_prompt(name, graph, None)
            assert valid and outputs == [end], (error, errors, outputs)
            await executor.execute_async(graph, name, extra_data={"extra_pnginfo": {"workflow": {"id": name}}},
                                         execute_outputs=outputs)
            assert executor.success, executor.status_messages
            receipts = executor.history_result["outputs"]
            result, = receipts[end]["astrophoto_results"]
            assert result["width"] == result["height"] == 2
            path = Path(result["result"])
            assert path.is_relative_to(temp / "data")
            assert receipts[str(int(end) - 1)]["astrophoto_paths"] == [str(path)]
            np.testing.assert_array_equal(fits.getdata(path), x * scale)
            if name == "sequence":
                frames = Path(receipts["2"]["astrophoto_paths"][0])
                assert {p.name for p in frames.iterdir()} == set(original)
            assert {p.name: p.read_bytes() for p in source.iterdir()} == original
            print(f"{name}: {scale}X verified")

        sequence = temp / "hundred"
        sequence.mkdir()
        for i in range(1, 101):
            fits.writeto(sequence / f"Light_{i:04}.fit", np.full((8, 8), i, dtype="float32"))
        names = sorted(p.name for p in sequence.iterdir())
        for selected, expected in [(names[:17], 18), (names[:12], 13), (names[31:32], 64)]:
            graph = {
                "1": {"class_type": "AstroPhotoFolderSource", "inputs": {"source": str(sequence)}},
                "2": {"class_type": "AstroPhotoExtractFiles", "inputs": {
                    "folder_path": ["1", 0], "selection": json.dumps(selected)}},
                "3": {"class_type": "TestMultiplyPixelsBatch", "inputs": {"image": ["2", 0], "factor": 2.0}},
                "4": {"class_type": "TestAverage", "inputs": {"frames": ["3", 0]}},
                "5": {"class_type": "TestResult", "inputs": {"image": ["4", 0]}},
            }
            name = f"selection-{len(selected)}"
            valid, error, outputs, errors = await execution.validate_prompt(name, graph, None)
            assert valid and "5" in outputs, (error, errors, outputs)
            await executor.execute_async(graph, name, extra_data={"extra_pnginfo": {"workflow": {"id": "selection"}}},
                                         execute_outputs=outputs)
            assert executor.success, executor.status_messages
            receipts = executor.history_result["outputs"]
            for key in ("2", "3"):
                path = Path(receipts[key]["astrophoto_paths"][0])
                assert sorted(p.name for p in path.iterdir()) == selected
            result, = receipts["5"]["astrophoto_results"]
            np.testing.assert_array_equal(fits.getdata(result["result"]), np.full((8, 8), expected))
            print(f"{name}: {expected} verified")
        assert sorted(p.name for p in sequence.iterdir()) == names
    finally:
        await caching.unregister_provider(provider)
        runtime.lifecycle.close()
        runtime.runlog.close()


def graphs(source: Path):
    """Yield the expected producer and terminal records for both topologies."""
    def node(name, **inputs):
        return {"class_type": name, "inputs": inputs}

    yield "branch", {
        "1": node("AstroPhotoFileSource", source=str(source / "a.fit")),
        "2": node("TestMultiplyPixels", image=["1", 0], factor=2.0),
        "3": node("TestMultiplyPixels", image=["1", 0], factor=3.0),
        "4": node("TestAdd", left=["2", 0], right=["3", 0]),
        "5": node("TestResult", image=["4", 0]),
    }, "5", 5
    yield "sequence", {
        "1": node("AstroPhotoFolderSource", source=str(source)),
        "2": node("TestMultiplyPixelsBatch", image=["1", 0], factor=2.0),
        "3": node("TestAverage", frames=["2", 0]),
        "4": node("TestResult", image=["3", 0]),
    }, "4", 4


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    sys.path[:0] = [str(root / "src"), str(root.parents[1])]
    import comfy.options

    comfy.options.enable_args_parsing()
    with TemporaryDirectory() as directory:
        asyncio.run(exercise(Path(directory).resolve()))
