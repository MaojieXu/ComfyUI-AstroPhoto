"""Verify GraXpert port and exchange constraints without starting any program."""

import numpy
import pytest

from astrophoto.nodes import register_software_bundles
from astrophoto_software.graxpert.adapter.image_exchange import publish_exchange_output, write_exchange_input
from astrophoto_software.graxpert.adapter.models import select_installed_model
from astrophoto_software.graxpert.bundle import GRAXPERT_SOFTWARE_BUNDLE


def test_graxpert_image_contract(tmp_path, monkeypatch):
    """Check declarations, model selection and a tiny private FITS round trip."""
    registered_node_entries = register_software_bundles(GRAXPERT_SOFTWARE_BUNDLE)
    assert len(registered_node_entries) == 8
    for registered_node_entry in registered_node_entries:
        declared_node_definition = registered_node_entry.declared_node_definition
        assert [source_image_port.node_port_identifier for source_image_port in declared_node_definition.declared_input_ports] == ["image"]
        expected_port_names = ["image"] if "Denoising" in declared_node_definition.node_type_identifier else ["image", "background"]
        assert [
            result_image_port.node_port_identifier for result_image_port in declared_node_definition.declared_output_ports
        ] == expected_port_names
    monkeypatch.setattr("astrophoto_software.graxpert.adapter.models.resolve_model_directory", lambda frame_operation_name: tmp_path)
    assert select_installed_model("denoising") == (None, False)
    (tmp_path / "1.0.1" / "bg_model").mkdir(parents=True)
    assert select_installed_model("denoising") == (None, True)
    for model_version_text in ("3.0.9", "3.0.10"):
        model_directory_path = tmp_path / model_version_text
        model_directory_path.mkdir()
        (model_directory_path / "model.onnx").write_bytes(b"fixture")
    assert select_installed_model("denoising")[0] == tmp_path / "3.0.10" / "model.onnx"
    for invalid_image_pixels in (numpy.zeros((2, 2, 4), dtype=numpy.float32), numpy.full((2, 2, 1), numpy.nan, dtype=numpy.float32)):
        with pytest.raises(ValueError):
            write_exchange_input(tmp_path / "invalid.fits", invalid_image_pixels)
    for image_channel_count in (1, 3):
        source_image_pixels = numpy.linspace(0, 1, 6 * image_channel_count, dtype=numpy.float32).reshape(2, 3, image_channel_count)
        input_file_path = tmp_path / f"input-{image_channel_count}.fits"
        destination_image_path = tmp_path / f"result-{image_channel_count}.npy"
        write_exchange_input(input_file_path, source_image_pixels)
        with pytest.raises(ValueError):
            publish_exchange_output(input_file_path, destination_image_path, (3, 2, image_channel_count), numpy.save)
        assert not destination_image_path.exists()
        publish_exchange_output(input_file_path, destination_image_path, source_image_pixels.shape, numpy.save)
        numpy.testing.assert_array_equal(numpy.load(destination_image_path), source_image_pixels, strict=True)
