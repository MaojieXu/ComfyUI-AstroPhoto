"""Explicit Siril node catalog. Importing it never launches the CLI."""

from astrophoto.nodes import ExternalProgram, SoftwareBundle, load_i18n

from .adapter import driver, session
from .registry import NODES

software_locale_catalog = load_i18n(__file__)

SirilBundle = SoftwareBundle(
    id="siril",
    name=software_locale_catalog.name,
    description=software_locale_catalog.description,
    nodes=NODES,
    external=ExternalProgram(
        download_url="https://siril.org/download/",
        detect=driver.detect,
        validate=driver.validate,
        create=driver.SirilDriver,
        shutdown=session.shutdown,
    ),
)
