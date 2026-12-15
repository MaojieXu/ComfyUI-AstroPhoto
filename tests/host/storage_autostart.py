"""Verify V3 startup with an empty disposable data root and no browser."""

import asyncio
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


async def exercise(temp: Path):
    """Use the real host and lifecycle without binding a second public MCP port."""
    import execution
    import folder_paths
    from server import PromptServer
    from astrophoto.host.extension import AstroPhotoExtension

    folder_paths.set_user_directory(str(temp / "user"))
    server = PromptServer(asyncio.get_running_loop(), execution.NoAssets(execution.args))
    root = temp / "data"
    assert not root.exists()
    execution.args.multi_user = True
    extension = AstroPhotoExtension()
    await extension.on_load()
    runtime = extension.runtime
    assert runtime.config.data_home == root
    try:
        second = AstroPhotoExtension()
        await second.on_load()
        assert second.runtime is runtime
        await asyncio.wait_for(asyncio.to_thread(runtime.lifecycle.wait), timeout=30)
        assert runtime.lifecycle.phase == "ready"
        assert (root / "database/assets.db").is_file()
        print("V3 automatic open and reuse verified")
    finally:
        server.app.freeze()
        await server.app.cleanup()
    assert runtime.lifecycle.phase == "closed"
    print("shutdown verified")


if __name__ == "__main__":
    repo = Path(__file__).resolve().parents[2]
    sys.path[:0] = [str(repo / "src"), str(repo.parents[1])]
    import comfy.options

    comfy.options.enable_args_parsing()
    with TemporaryDirectory() as directory:
        os.environ["ASTROPHOTO_DATA_HOME"] = str(Path(directory) / "data")
        asyncio.run(exercise(Path(directory)))
