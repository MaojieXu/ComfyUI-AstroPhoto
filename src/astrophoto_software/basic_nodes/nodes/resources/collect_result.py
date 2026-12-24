"""Declare the resource node that collects an image result."""

from astrophoto.nodes import Input, NodeDefinition, Parameter, Preview, Text

image_source = Input.image("source", label=Text("Image", "输入图像"))

NODE = NodeDefinition(
    "AstroPhotoCollectResult",
    Text("Collect Result", "结果入库"),
    (),
    None,
    Text("Import an image result or master frame into the library.", "将图像结果或主帧导入素材库。"),
    inputs=(image_source,),
    parameters=(Parameter("catalog", Text("Import settings", "入库设置"), "", resource="image-catalog"),),
    components=(Preview(image_source),),
    resource="collect_image",
    terminal=True,
)
