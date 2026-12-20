"""Bind the host's import capability only for the lifetime of a formal execution."""

from functools import partial

from ..host.node_import import import_source


def image_import(storage):
    """Submit only images and master frames."""
    return partial(import_source, storage, expected="image")


def folder_import(storage):
    """Submit a single collection task for the whole directory."""
    return partial(import_source, storage, expected="folder")
