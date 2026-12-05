"""MCP component bundled with the AstroPhoto extension."""

from pathlib import Path
import tomllib

with (Path(__file__).resolve().parents[3] / 'pyproject.toml').open('rb') as stream:
    __version__ = tomllib.load(stream)['project']['version']
