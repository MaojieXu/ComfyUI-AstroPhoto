import asyncio
import json


def test_business_node_descriptions_and_output_tooltips_are_bilingual(extension):
    plugin = asyncio.run(extension.module.comfy_entrypoint())
    classes = asyncio.run(plugin.get_node_list())
    translations = json.loads((extension.root / "locales/zh/nodeDefs.json").read_text(encoding="utf-8"))
    for node in classes:
        schema = node.define_schema()
        translation = translations[schema.node_id]
        assert schema.description and translation.get("description"), schema.node_id
        assert translation.get("display_name"), f"{schema.node_id}: Chinese display name"
        tooltips = {item.id: item.options.get("tooltip") for item in schema.inputs}
        for input_id, entry in translation.get("inputs", {}).items():
            assert entry.get("name"), f"{schema.node_id} input {input_id}: Chinese name"
            if tooltips.get(input_id):
                assert entry.get("tooltip"), f"{schema.node_id} input {input_id}: Chinese tooltip"
        for index, output in enumerate(schema.outputs):
            assert getattr(output, "tooltip", None), f"{schema.node_id} output {index}: English tooltip"
            assert translation.get("outputs", {}).get(str(index), {}).get("tooltip"), f"{schema.node_id} output {index}: Chinese tooltip"


def test_node_catalog_lists_every_registered_node(extension):
    plugin = asyncio.run(extension.module.comfy_entrypoint())
    catalog = (extension.root / "docs/modules/nodes.md").read_text(encoding="utf-8")
    for node in asyncio.run(plugin.get_node_list()):
        node_id = node.define_schema().node_id
        assert f"`{node_id}`" in catalog, f"docs/modules/nodes.md is missing {node_id}"


def test_v3_registration_and_definition(extension):
    module = extension.module
    assert not hasattr(module, "NODE_CLASS_MAPPINGS")
    plugin = asyncio.run(module.comfy_entrypoint())
    classes = asyncio.run(plugin.get_node_list())
    assert classes == asyncio.run(plugin.get_node_list())
    by_id = {node.define_schema().node_id: node for node in classes}
    assert len(by_id) == len(classes)
    native = {node_id for node_id in by_id if not node_id.startswith("AstroPhotoSiril")}
    assert native == {"AstroPhotoFileSource", "AstroPhotoFolderSource", "AstroPhotoAggregate",
                      "AstroPhotoExtractFiles", "AstroPhotoCollectResult", "AstroPhotoExtractFile", "AstroPhotoCollectFolder"}
    from scripts.node_locales import sync

    assert sync(check=True)
    assert all(by_id[node_id].define_schema().category == "AstroPhoto/Common Nodes" for node_id in native)
    for name, kind in (("ExtractFile", "IMAGE_PATH"), ("ExtractFiles", "FOLDER_PATH")):
        assert [p.io_type for p in by_id["AstroPhoto" + name].define_schema().outputs] == [kind]
    file = by_id["AstroPhotoFileSource"].define_schema()
    folder = by_id["AstroPhotoFolderSource"].define_schema()
    aggregate = by_id["AstroPhotoAggregate"].define_schema()
    assert file.outputs[0].io_type == "IMAGE_PATH"
    assert folder.outputs[0].io_type == aggregate.outputs[0].io_type == "FOLDER_PATH"
    assert len(file.outputs) == len(folder.outputs) == 1
    assert (extension.root / module.WEB_DIRECTORY / "main.js").is_file()
