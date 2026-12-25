"""Create deterministic FITS media fixtures for performance workflows."""

from pathlib import Path

import numpy
from astropy.io import fits


def create_fits_sources(
    output_root_path: Path,
    source_file_count: int,
    *,
    image_width_pixels: int = 64,
    image_height_pixels: int = 64,
    random_generation_seed: int = 20261219,
) -> list[Path]:
    """Create deterministic FITS source files for benchmark workflows.

    Args:
        output_root_path: Directory that receives the generated source files.
        source_file_count: Number of FITS files to create.
        image_width_pixels: Generated frame width in pixels.
        image_height_pixels: Generated frame height in pixels.
        random_generation_seed: Seed for deterministic uint16 pixel generation.

    Returns:
        Generated source file paths in frame index order.
    """
    if source_file_count < 1:
        raise ValueError("Expected at least one generated FITS source")
    output_root_path.mkdir(parents=True, exist_ok=True)
    random_pixel_generator = numpy.random.default_rng(random_generation_seed)
    generated_source_paths: list[Path] = []
    for source_frame_index in range(source_file_count):
        source_file_path = output_root_path / f"source_frame_{source_frame_index:04d}.fits"
        random_frame_pixels = random_pixel_generator.integers(
            0,
            60_000,
            (image_height_pixels, image_width_pixels),
            dtype=numpy.uint16,
        )
        fits.writeto(source_file_path, random_frame_pixels, overwrite=True)
        generated_source_paths.append(source_file_path)
    return generated_source_paths
