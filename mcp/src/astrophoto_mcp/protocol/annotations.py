"""Advertised tool hints, one constant per published hint set."""

from pydantic import MISSING

READ = {'readOnlyHint': True, 'openWorldHint': False}
WRITE = {'destructiveHint': False, 'openWorldHint': False}
DELETE = {'destructiveHint': True, 'openWorldHint': False}
DELETE_NON_IDEMPOTENT = {'destructiveHint': True, 'idempotentHint': False, 'openWorldHint': False}
WRITE_IDEMPOTENT = {'idempotentHint': True, 'openWorldHint': False}
UNSET = MISSING
