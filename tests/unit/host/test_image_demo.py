"""Limit the development catalog to the dedicated checkout and data root."""

import pytest

from astrophoto.host import extension


@pytest.mark.parametrize(
    ("demo_directory_name", "is_source_installed", "expected_demo_result"),
    [("image-demo", True, True), ("dev-home", True, False), ("image-demo", False, False)],
)
def test_development_catalog_requires_both_the_source_and_dedicated_home(
    tmp_path,
    monkeypatch,
    demo_directory_name,
    is_source_installed,
    expected_demo_result,
):
    monkeypatch.setattr(extension, "__file__", str(tmp_path / "src/astrophoto/host/extension.py"))
    if is_source_installed:
        demo_catalog_file = tmp_path / "src/astrophoto_software/image_demo.py"
        demo_catalog_file.parent.mkdir(parents=True)
        demo_catalog_file.touch()
    configured_data_home = tmp_path / ".artifact" / demo_directory_name / ".astrophoto"

    assert extension._is_dedicated_image_demo_home(configured_data_home) is expected_demo_result
