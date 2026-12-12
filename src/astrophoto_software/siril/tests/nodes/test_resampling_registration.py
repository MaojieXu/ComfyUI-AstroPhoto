import asyncio


def test_resampling_node_contract(extension):
    plugin = asyncio.run(extension.module.comfy_entrypoint())
    nodes = asyncio.run(plugin.get_node_list())
    node = next(item for item in nodes if item.define_schema().node_id == "AstroPhotoSiril_resample")
    schema = node.define_schema()
    assert [item.id for item in schema.inputs] == ["image_path", "folder_path", "mode", "scale", "size", "interpolation", "clamp", "astrophoto_result_scope"]
    assert [item.io_type for item in schema.outputs] == ["IMAGE_PATH", "FOLDER_PATH"]
    assert schema.inputs[3].options["default"] == 0.5
