"""ComfyUI extension entry point. MCP is independently launched."""

from .astrophoto.host.extension import AstroPhotoExtension

WEB_DIRECTORY = "./js"


async def comfy_entrypoint() -> AstroPhotoExtension:
    from .extension.siril.bundle import SirilBundle

    return AstroPhotoExtension(extensions=(SirilBundle(),))


__all__ = ["comfy_entrypoint", "WEB_DIRECTORY"]
