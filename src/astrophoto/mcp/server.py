"""The only FastMCP factory: assemble implemented domains and packaged skills."""

from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastmcp import FastMCP
from fastmcp.skills.provider import SkillsDirectoryProvider

from . import __version__
from .api.canvas import CanvasClient
from .api.equipment.client import EquipmentAPI
from .api.http import HTTPSession
from .api.library.client import LibraryAPI, LibraryClient
from .api.projects.client import ProjectAPI
from .api.workflow import WorkflowClient
from .config import direct_url, resolve_comfy_url
from .discovery import CategoryDisclosure, register_discovery
from .runtime.connections import ConnectionMiddleware, ConnectionRegistry, SessionObserver
from .runtime.runlog import McpEventSink, RunLog, ToolRunLog
from .runtime.task_origins import TaskOrigins
from .tools.canvas import register_canvas_tools
from .tools.equipment import register_equipment
from .tools.library import register_library
from .tools.node_tuning import register_node_tools
from .tools.projects import register_projects
from .tools.workflow import register_workflow_tools

SKILLS_DIRECTORY = Path(__file__).with_name("skills")

INSTRUCTIONS = """AstroPhoto MCP manages astrophotography equipment, equipment groups, assets, projects and
ComfyUI workflows for the AstroPhoto extension.

Call usage_guide once before the first business tool call. Then discover tools
progressively: list_tool_categories, list_category_tools for the relevant category, then
call_tool with the chosen tool name and arguments.

Do not confirm a deletion without inspecting its impact and obtaining explicit user
approval. Canvas edits never submit a workflow to the queue."""


def create_server(base_url: str, *, transport: httpx.AsyncBaseTransport | None = None,
                  connections: ConnectionRegistry | None = None, host_instance_id: str | None = None,
                  route_prefix=None, event_sink: McpEventSink | None = None,
                  equipment_lookup=None) -> FastMCP:
    disclosure = CategoryDisclosure()
    http = HTTPSession(transport, host_instance_id=host_instance_id, route_prefix=route_prefix)
    runlog = RunLog(event_sink)

    @asynccontextmanager
    async def lifespan(server):
        async with http.lifespan(server), runlog.lifespan():
            yield

    server = FastMCP("ComfyUI AstroPhoto", version=__version__, instructions=INSTRUCTIONS,
                     on_duplicate="error", lifespan=lifespan)
    server.add_middleware(ToolRunLog(runlog))
    if connections is not None:
        server.add_middleware(ConnectionMiddleware(connections))

    server.local_provider.add_transform(disclosure)
    register_discovery(server, disclosure)
    url = resolve_comfy_url(base_url)
    origins = TaskOrigins(url, transport, http) if host_instance_id is not None else None
    if direct_url(url):
        equipment = EquipmentAPI(url, transport, session=http)
        register_equipment(server, equipment, equipment_lookup)
        register_library(server, LibraryClient(LibraryAPI(url, transport, session=http)), origins)
        register_projects(server, ProjectAPI(url, transport, session=http))
        canvas = CanvasClient(url, transport, session=http)
        register_canvas_tools(server, canvas, connections)
        register_workflow_tools(server, WorkflowClient(canvas))
        register_node_tools(server, canvas)
    # Only package-owned business skills can be served. Never discover .agents/
    # or user home directories. The official provider validates each skill and
    # fails startup for invalid content.
    if SKILLS_DIRECTORY.is_dir() and any(SKILLS_DIRECTORY.rglob("SKILL.md")):
        server.add_provider(SkillsDirectoryProvider(SKILLS_DIRECTORY))
    return server


def create_http_app(host_url: str, host_instance_id: str, connections: ConnectionRegistry, *, route_prefix,
                    event_sink=None, equipment_lookup=None):
    """Create a stateful HTTP endpoint bound to the host that started it."""
    server = create_server(host_url, connections=connections, host_instance_id=host_instance_id,
                           route_prefix=route_prefix, event_sink=event_sink, equipment_lookup=equipment_lookup)
    return SessionObserver(server.http_app(path="/mcp", stateless_http=False), connections)
