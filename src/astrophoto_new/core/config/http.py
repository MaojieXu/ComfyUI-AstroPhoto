"""HTTP body budgets. Routes may impose their own limits, including zero."""

DEFAULT_JSON_LIMIT = 64 * 1024
MEDIA_MANIFEST_JSON_LIMIT = 4 * 1024**2
READ_CHUNK_BYTES = 8192
