"""Median integration of a selected FITS directory."""

from .imaging import image_node


def stack(env, folder, checkpoint):
    """Keep pixels without coverage invalid."""
    import numpy as np

    def combine(block):
        data = np.ma.masked_invalid(block)
        return np.ma.median(data, axis=0).filled(np.nan), None

    return env.integrate(folder, checkpoint, combine)


NODE = image_node("Median Stack", "中值叠加", "Integration", stack, stack=True)
