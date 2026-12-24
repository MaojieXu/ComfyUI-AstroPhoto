"""Limit the development catalog to the dedicated checkout and data root."""

import pytest

from astrophoto.host import extension


@pytest.mark.parametrize(
    ("location", "installed", "expected"), [("image-demo", True, True), ("dev-home", True, False), ("image-demo", False, False)]
)
def test_development_catalog_requires_both_the_source_and_dedicated_home(tmp_path, monkeypatch, location, installed, expected):
    monkeypatch.setattr(extension, "__file__", str(tmp_path / "src/astrophoto/host/extension.py"))
    if installed:
        catalog = tmp_path / "src/astrophoto_software/image_demo.py"
        catalog.parent.mkdir(parents=True)
        catalog.touch()
    home = tmp_path / ".artifact" / location / ".astrophoto"

    assert extension._is_image_demo(home) is expected
