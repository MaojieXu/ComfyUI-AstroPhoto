"""Built-in data sources, selection and library sinks."""

from pathlib import Path

from . import Input, NodeDefinition, Output, Parameter, Preview, SoftwareBundle, Text

file_path = Output.image("file_path", label=Text("Selected file", "文件路径"))
imported_file = Output.image("file_path", label=Text("Source · File path", "来源 · 文件路径"))
folder_path = Output("folder_path", Text("Folder path", "目录路径"), "folder")
collected_folder = Output("folder_path", Text("Collected folder", "汇集目录"), "folder")
selected_folder = Output("folder_path", Text("Selected folder", "选集目录"), "folder")
folder = Input[tuple[Path, ...]]("folder_path", "folder", Text("Input folder", "输入目录"))
files = Input[tuple[Path, ...]]("files", "image", Text("Files", "文件"), prefix="file")
folders = Input[tuple[Path, ...]]("folders", "folder", Text("Folders", "目录"), prefix="folder")
image_source = Input.image("source", label=Text("Image", "输入图像"))
folder_source = Input[tuple[Path, ...]]("source", "folder", Text("Folder", "输入目录"))

core_nodes = SoftwareBundle(
    "core",
    Text("Common Nodes", "公用节点"),
    Text("Sources, selections and library imports.", "数据来源、选集和素材入库。"),
    (
        NodeDefinition(
            "AstroPhotoFileSource",
            Text("Import File", "导入文件"),
            (imported_file,),
            None,
            Text("Read a local file, library image or video.", "读取本地文件、素材库单图或视频。"),
            parameters=(Parameter("source", Text("File", "文件"), "", resource="file-source"),),
            components=(Preview(imported_file),),
            resource="file",
        ),
        NodeDefinition(
            "AstroPhotoFolderSource",
            Text("Import Folder", "导入文件夹"),
            (folder_path,),
            None,
            Text("Read a local folder or a library sequence.", "读取本地文件夹或素材库序列。"),
            parameters=(Parameter("source", Text("Folder", "文件夹"), "", resource="folder-source"),),
            components=(Preview(folder_path),),
            resource="folder",
        ),
        NodeDefinition(
            "AstroPhotoAggregate",
            Text("Collect Files", "汇集文件"),
            (collected_folder,),
            None,
            Text("Collect files and first-level folder members.", "汇集文件和目录首层成员。"),
            inputs=(files, folders),
            components=(Preview(collected_folder),),
            resource="aggregate",
            terminal=True,
        ),
        NodeDefinition(
            "AstroPhotoExtractFile",
            Text("Extract File", "提取单图"),
            (file_path,),
            None,
            Text("Reference one selected file from the input folder.", "引用输入目录中所选的一张图。"),
            inputs=(folder,),
            parameters=(Parameter("selection", Text("Select file", "选择文件"), "", relative_to=folder, resource="member"),),
            components=(Preview(file_path),),
            resource="extract",
        ),
        NodeDefinition(
            "AstroPhotoExtractFiles",
            Text("Select Files", "筛选文件"),
            (selected_folder,),
            None,
            Text("Publish the selected files as one directory.", "将所选文件发布为一个目录。"),
            inputs=(folder,),
            parameters=(Parameter("selection", Text("Select files", "选择文件"), "[]", relative_to=folder, resource="members"),),
            components=(Preview(folder, selected_folder, default=selected_folder),),
            resource="select",
            terminal=True,
        ),
        NodeDefinition(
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
        ),
        NodeDefinition(
            "AstroPhotoCollectFolder",
            Text("Collect Folder", "目录入库"),
            (),
            None,
            Text("Import the connected folder as a sequence.", "将输入目录作为一个序列导入素材库。"),
            inputs=(folder_source,),
            parameters=(Parameter("catalog", Text("Import settings", "入库设置"), "", resource="folder-catalog"),),
            components=(Preview(folder_source),),
            resource="collect_folder",
            terminal=True,
        ),
    ),
)
