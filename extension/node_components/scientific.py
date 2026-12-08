"""Storage context and native path ports shared by scientific nodes."""

from comfy_api.latest import io

from ...astrophoto.core.errors import StorageError

ImagePath = io.Custom("IMAGE_PATH")
FolderPath = io.Custom("FOLDER_PATH")


class ScientificNode:
    """Access the trusted AstroPhoto storage bound by the host."""

    runtime = None

    @classmethod
    def storage(cls):
        """Return the active library for a trusted host."""
        if cls.runtime is None or cls.runtime.storage is None:
            raise StorageError("STORAGE_UNAVAILABLE")
        if not cls.runtime.trusted_local:
            raise StorageError("UNAUTHORIZED_STORAGE_OPERATION")
        return cls.runtime.storage

    @classmethod
    def fingerprint_inputs(cls, **_inputs):
        """Re-resolve paths and process each workflow invocation."""
        return float("nan")
