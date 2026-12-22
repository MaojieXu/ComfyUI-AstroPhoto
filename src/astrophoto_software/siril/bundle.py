"""Explicit Siril node catalog. Importing it never launches the CLI."""

from astrophoto.node_sdk import ExternalProgram, SoftwareBundle, Text

from . import driver, session
from .registry import NODES

SirilBundle = SoftwareBundle(
    id="siril",
    name=Text("Siril", "Siril"),
    description=Text("Astronomical image processing with Siril CLI.", "使用 Siril CLI 处理天文图像。"),
    nodes=NODES,
    external=ExternalProgram(
        download_url="https://siril.org/download/",
        detect=driver.detect,
        validate=driver.validate,
        create=driver.SirilDriver,
        shutdown=session.shutdown,
    ),
)
