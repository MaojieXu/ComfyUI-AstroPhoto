"""The only FastMCP factory: assemble implemented domains and packaged skills."""

from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastmcp import Context, FastMCP
from fastmcp.exceptions import ToolError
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
from .runtime.connections import ConnectionMiddleware, ConnectionRegistry, SessionObserver, session_id
from .runtime.runlog import RunLog, ToolRunLog, log_root
from .runtime.task_origins import TaskOrigins
from .tools.canvas import register_canvas_tools
from .tools.equipment import register_equipment
from .tools.equipment_groups import register_equipment_groups
from .tools.library import register_library
from .tools.node_tuning import register_node_tools
from .tools.projects import register_projects
from .tools.status import register_status
from .tools.workflow import register_workflow_tools

SKILLS_DIRECTORY = Path(__file__).with_name("skills")

INSTRUCTIONS = """AstroPhoto MCP connects an agent to the AstroPhoto extension for ComfyUI.
AstroPhoto provides persistent management of astrophotography equipment, equipment groups,
assets and projects. The extension also provides ComfyUI nodes; this MCP exposes the
management capabilities described below.

Discover tools progressively: call list_tool_categories to see available categories;
call list_category_tools with the relevant category to obtain tool names, descriptions and
input schemas; then call call_tool with the selected tool name and arguments. Choose only
the categories relevant to the user's task.

Categories: connection (MCP version and connection status), equipment
(individual equipment), equipment_groups (groups and their members), library (assets,
imports, subframes, source folders and calibration bindings), projects (projects, logical
folders and asset references),
canvas (find node types, inspect and edit open graphs), workflow (files, execution and job outputs),
and node (inspect a node input and compare one parameter preview at a time).
Before your first AstroPhoto tool call, call connect once with the role
parameter set to a recognizable name of your choice, such as "Codex" or
"Workflow Assistant". Keep the name within 120 characters and do not
include secrets or sensitive information. If the result has
associated=false, do not report that your identity was registered.

When the connection is unclear, check connection_status. Equipment, library, and project list results
use continue_with for pagination;
codes are private, expire, and are bound to their operation and storage. Library deletion removes managed copies
while preserving external originals. Inspect deletion impact and obtain explicit user approval
before confirming associated changes; file protections remain independent.
Use the returned schemas and report results and errors accurately. Use canvas_list_sessions
to identify a live page before editing. Canvas edits do not submit a workflow to the queue."""


def create_server(base_url: str, *, transport: httpx.AsyncBaseTransport | None = None,
                  connections: ConnectionRegistry | None = None, host_instance_id: str | None = None, root_provider=None, route_prefix=None) -> FastMCP:
    disclosure = CategoryDisclosure()
    http = HTTPSession(transport, host_instance_id=host_instance_id, route_prefix=route_prefix)
    runlog = RunLog(log_root(), root_provider=(root_provider or (lambda: None)) if host_instance_id is not None else None)

    @asynccontextmanager
    async def lifespan(server):
        async with http.lifespan(server), runlog.lifespan():
            yield

    server = FastMCP("ComfyUI AstroPhoto", version=__version__, instructions=INSTRUCTIONS,
                     on_duplicate="error", lifespan=lifespan)
    server.add_middleware(ToolRunLog(runlog))
    if connections is not None:
        server.add_middleware(ConnectionMiddleware(connections))

    @server.tool
    async def connect(ctx: Context, role: str | None = None) -> dict:
        """Optionally name this MCP connection; the name is not authentication."""
        role = role.strip() if role else None
        if role and len(role) > 120:
            raise ToolError("INVALID_ROLE: role must be at most 120 characters")
        sid = session_id(ctx)
        associated = bool(connections and sid and connections.set_role(sid, role))
        if associated:
            connections.register(role)
        elif connections:
            connections.registration_unassociated()
        return {"associated": associated, "role": role if associated else None}

    server.local_provider.add_transform(disclosure)
    register_discovery(server, disclosure)
    url = resolve_comfy_url(base_url)
    origins = TaskOrigins(url, transport, http) if host_instance_id is not None else None
    register_status(server, url, transport=transport, session=http)
    if direct_url(url):
        equipment = EquipmentAPI(url, transport, session=http)
        register_equipment(server, equipment)
        register_equipment_groups(server, equipment)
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


def create_http_app(host_url: str, host_instance_id: str, connections: ConnectionRegistry, *, route_prefix, root_provider=None):
    """Create a stateful HTTP endpoint bound to the host that started it."""
    server = create_server(host_url, connections=connections, host_instance_id=host_instance_id, root_provider=root_provider, route_prefix=route_prefix)
    return SessionObserver(server.http_app(path="/mcp", stateless_http=False), connections)
