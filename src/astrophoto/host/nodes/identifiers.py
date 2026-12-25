"""Convert between ComfyUI execution and cache node identifiers."""


def convert_execution_to_cache_node_identifier(execution_node_identifier: str) -> str:
    """Convert a colon-separated execution node identifier into a dot-separated cache identifier.

    Args:
        execution_node_identifier: ComfyUI execution node identifier such as ``12:34``.

    Returns:
        Cache node identifier such as ``12.34``.
    """
    return execution_node_identifier.replace(":", ".")


def convert_cache_to_execution_node_identifier(cache_node_identifier: str) -> str:
    """Convert a dot-separated cache node identifier into a colon-separated execution identifier.

    Args:
        cache_node_identifier: Cache node identifier such as ``12.34``.

    Returns:
        ComfyUI execution node identifier such as ``12:34``.
    """
    return cache_node_identifier.replace(".", ":")
