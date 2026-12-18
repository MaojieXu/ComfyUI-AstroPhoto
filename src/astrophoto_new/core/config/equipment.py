"""Equipment and setup pagination and confirmation policies."""

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200
DELETE_CONFIRMATION_TTL_SECONDS = 300
# Covers a case-folded 128-character name, integer ID, encoding and signature.
MAX_EQUIPMENT_TOKEN_LENGTH = 4096
