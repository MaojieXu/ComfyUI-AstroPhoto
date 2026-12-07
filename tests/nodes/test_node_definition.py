from importlib import import_module


def test_declaration_builds_schema_and_locale_and_forwards_execution(extension):
    from comfy_api.latest import io

    definition = import_module(f"{extension.module.__name__}.astrophoto.workflow.node_definition")
    registry = import_module(f"{extension.module.__name__}.nodes.registry")
    text = definition.LocalizedText

    def backend(cls, image_path, strength, scope=""):
        return io.NodeOutput(image_path, ui={"values": [cls.runtime, strength, scope]})

    node = definition.NodeDefinition(
        node_id="AstroPhotoTestStretch",
        display_name=text("Test stretch", "测试拉伸"),
        description=text("Stretch an image.", "拉伸图像。"),
        category="AstroPhoto/Test",
        backend=backend,
        inputs=(definition.Input("image_path", "IMAGE_PATH", display_name=text("Image", "图像")),),
        parameters=(definition.Input("strength", "Float", default=10.0, tooltip=text("Strength", "强度")),),
        extra_inputs=(definition.Input("scope", "String", optional=True, socketless=True),),
        outputs=(definition.Output("path", "IMAGE_PATH", display_name=text("Output", "输出")),),
        preview=definition.PreviewConfig(trigger="parameter_change"),
        hidden=lambda: [io.Hidden.unique_id],
        is_output_node=True,
        search_aliases=("test stretch",),
        with_node_context=True,
    )
    assert node.locale == {
        "display_name": "测试拉伸",
        "description": "拉伸图像。",
        "inputs": {"image_path": {"name": "图像"}, "strength": {"tooltip": "强度"}},
        "outputs": {"0": {"name": "输出"}},
    }

    (node_type,) = registry.registered_nodes((node,))
    class NativeNode(io.ComfyNode):
        pass

    assert registry.registered_nodes((NativeNode,), (), (node,)) == (NativeNode, node_type)
    assert issubclass(node_type, io.ComfyNode)
    schema = node_type.define_schema()
    assert schema.node_id == node.node_id
    assert schema.display_name == "Test stretch"
    assert schema.is_output_node is True
    assert schema.hidden == [io.Hidden.unique_id]
    assert schema.search_aliases == ["test stretch"]
    assert [port.id for port in schema.inputs] == ["image_path", "strength", "scope"]
    assert schema.inputs[0].io_type == "IMAGE_PATH"
    assert schema.inputs[1].options == {"default": 10.0, "tooltip": "Strength"}
    assert schema.inputs[2].options == {"optional": True, "socketless": True}
    assert schema.outputs[0].id == "path"
    assert schema.outputs[0].display_name == "Output"
    assert node_type.astrophoto_preview is node.preview

    node_type.runtime = "host runtime"
    result = node_type.execute(image_path="image.fit", strength=3.0)
    assert result.result == ("image.fit",)
    assert result.ui == {"values": ["host runtime", 3.0, ""]}
    assert node_type.execute("image.fit", 3.0).result == result.result


def test_ordinary_python_backend_returns_native_outputs(extension):
    definition = import_module(f"{extension.module.__name__}.astrophoto.workflow.node_definition")
    label = definition.LocalizedText("Test", "测试")

    def backend(number):
        return number, number + 1

    common = {
        "node_id": "AstroPhotoTest",
        "display_name": label,
        "description": label,
        "category": "AstroPhoto/Test",
        "parameters": (definition.Input("number", "Int"),),
        "backend": backend,
    }
    first = definition.Output("first", "Int")
    second = definition.Output("second", "Int")
    multiple = definition.NodeDefinition(**common, outputs=(first, second)).load()
    assert multiple.execute(number=4).result == (4, 5)

    single = definition.NodeDefinition(**common, outputs=(first,)).load()
    assert single.execute(number=4).result == ((4, 5),)


def test_node_errors_use_a_bounded_code_prefixed_host_message(extension):
    definition = import_module(f"{extension.module.__name__}.astrophoto.workflow.node_definition")
    label = definition.LocalizedText("Test", "测试")

    def backend():
        raise definition.StorageError("SIRIL_RUN_FAILED", "x" * 500, details={"run_id": "a" * 32})

    node = definition.NodeDefinition(
        node_id="AstroPhotoTestFailure", display_name=label, description=label,
        category="AstroPhoto/Test", backend=backend, outputs=(definition.Output("out", "Int"),),
    ).load()
    try:
        node.execute()
    except definition.StorageError as exc:
        assert exc.code == "SIRIL_RUN_FAILED"
        assert exc.details == {"run_id": "a" * 32}
        assert len(str(exc)) == 200
        assert str(exc).startswith("AstroPhoto/SIRIL_RUN_FAILED: ")
        assert "x" in str(exc)
    else:
        raise AssertionError("expected StorageError")
