"""Check only file and port constraints, without invoking a product."""

import numpy
import pytest
from astropy.io import fits

from astrophoto_software.rc_astro.adapter.image_exchange import publish_exchange_output, write_exchange_input
from astrophoto_software.rc_astro.registry import RC_ASTRO_NODE_DEFINITIONS


def test_cli_image_contract(tmp_path):
    """Reject alpha and changed geometry, retaining Float32 values and row direction."""
    for product_node_definition in RC_ASTRO_NODE_DEFINITIONS:
        assert [source_image_port.node_port_identifier for source_image_port in product_node_definition.declared_input_ports] == ["image"]
        expected_port_names = ["starless", "stars"] if "StarXTerminator" in product_node_definition.node_type_identifier else ["image"]
        assert [
            result_image_port.node_port_identifier for result_image_port in product_node_definition.declared_output_ports
        ] == expected_port_names
    source_image_pixels = numpy.linspace(0, 1, 18, dtype=numpy.float32).reshape(2, 3, 3)
    input_file_path = tmp_path / "input.fits"
    output_file_path = tmp_path / "output.fits"
    destination_image_path = tmp_path / "output.npy"
    with pytest.raises(ValueError):
        write_exchange_input(input_file_path, numpy.zeros((2, 3, 4), dtype=numpy.float32))
    assert write_exchange_input(input_file_path, source_image_pixels) == source_image_pixels.shape
    assert fits.getheader(input_file_path)["ROWORDER"] == "TOP-DOWN"
    fits.writeto(output_file_path, numpy.moveaxis(source_image_pixels[::-1], 2, 0).copy(), fits.Header({"ROWORDER": "BOTTOM-UP"}))
    with pytest.raises(ValueError):
        publish_exchange_output(output_file_path, destination_image_path, (3, 2, 3), numpy.save)
    assert not destination_image_path.exists()
    publish_exchange_output(output_file_path, destination_image_path, source_image_pixels.shape, numpy.save)
    numpy.testing.assert_array_equal(numpy.load(destination_image_path), source_image_pixels, strict=True)
