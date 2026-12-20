"""Project and logical folder tools."""

from typing import Annotated

from fastmcp import Context, FastMCP
from pydantic import Field, MISSING

from ..operations.projects import deletion, references, tree
from ..protocol.annotations import DELETE, READ, UNSET, WRITE
from .schemas.projects import ProjectAssetInput
from .schemas.shared import DatedSort, Limit, LogicalPath, Name, Notes


def register_projects(server: FastMCP, services):
    @server.tool(annotations=READ)
    async def project_list(query: str | MISSING = UNSET, sort_by: DatedSort | MISSING = UNSET,
                           continue_with: str | None = None, limit: Limit | MISSING = UNSET, *, ctx: Context) -> dict:
        """Search unique project names and paginate the sorted results."""
        return await tree.list_projects(services, ctx, query=query, sort_by=sort_by,
                                        continue_with=continue_with, limit=limit)

    @server.tool(annotations=READ)
    async def project_get(project_name: Name, path: LogicalPath | MISSING = UNSET, continue_with: str | None = None,
                          limit: Limit | MISSING = UNSET, recursive: bool | MISSING = UNSET, *, ctx: Context) -> dict:
        """Read a folder's children or paginated descendants, or one asset reference, by logical path."""
        return await tree.get_project(services, ctx, project_name=project_name, path=path, limit=limit,
                                      recursive=recursive, continue_with=continue_with)

    @server.tool(annotations=WRITE)
    async def project_create(name: Name, notes: Notes | None = None) -> dict:
        """Create an empty project with a unique name."""
        return await tree.create_project(services, name=name, notes=notes)

    @server.tool(annotations=WRITE)
    async def project_update(project_name: Name, new_name: Name | MISSING = UNSET, notes: Notes | None | MISSING = UNSET) -> dict:
        """Update a project by its current exact name. Omit unchanged fields; null clears notes.

        new_name changes the project name. Returns changed and cleared visible fields.
        """
        return await tree.update_project(services, project_name=project_name, new_name=new_name, notes=notes)

    @server.tool(annotations=DELETE)
    async def project_delete(project_name: Name, confirmation: str | None = None,
                             confirmed: bool = False, *, ctx: Context) -> dict:
        """Remove a project after inspecting impact and obtaining explicit user approval.

        Call project_impact first: a deletion without its confirmation handle is refused.
        Project structure and references are removed; library records and files are kept.
        """
        return await deletion.delete_project(ctx, services, project_name=project_name, confirmation=confirmation,
                                             confirmed=confirmed)

    @server.tool(annotations=WRITE)
    async def project_create_folders(project_name: Name,
                                     paths: Annotated[list[LogicalPath], Field(min_length=1, max_length=1000)]) -> dict:
        """Create project-internal logical paths atomically, including missing parents.

        Each path starts with '/', e.g. paths=['/Raw/Lights']; paths are not host disk folders.
        Existing folders are retained; a conflict rolls back the batch.
        """
        return await tree.create_folders(services, project_name=project_name, paths=paths)

    @server.tool(annotations=WRITE)
    async def project_add_assets(project_name: Name, folder_path: LogicalPath,
                                 assets: Annotated[list[ProjectAssetInput], Field(min_length=1, max_length=100)]) -> dict:
        """Atomically add library assets by exact name to a project-internal logical folder.

        assets is a list of objects, e.g. [{name: M31 Light, alias: Lights}]. The optional
        alias changes only the project reference, not the library asset or file.
        """
        return await references.add_assets(services, project_name=project_name, folder_path=folder_path,
                                           assets=assets)

    @server.tool(annotations=WRITE)
    async def project_update_node(project_name: Name, path: LogicalPath, new_name: Name | None = None,
                                  new_parent_path: LogicalPath | None = None) -> dict:
        """Rename or move a project folder or asset alias, without changing the underlying file.

        path identifies the current project-internal item; new_name and new_parent_path
        specify its new name or destination logical folder, not a host disk path.
        """
        return await tree.update_node(services, project_name=project_name, path=path, new_name=new_name,
                                      new_parent_path=new_parent_path)

    @server.tool(annotations=DELETE)
    async def project_remove_node(project_name: Name, path: LogicalPath, confirmation: str | None = None,
                                  confirmed: bool = False, *, ctx: Context) -> dict:
        """Remove a logical node after inspecting impact and obtaining explicit user approval.

        Call project_impact first: a removal without its confirmation handle is refused.
        The node and its project references are removed; library records and files are kept.
        """
        return await deletion.remove_node(ctx, services, project_name=project_name, path=path,
                                          confirmation=confirmation, confirmed=confirmed)

    @server.tool(annotations=READ)
    async def project_impact(project_name: Name, path: LogicalPath = '/', *, ctx: Context) -> dict:
        """Inspect deletion effects and obtain a confirmation for explicit user approval."""
        return await deletion.project_impact(ctx, services, project_name=project_name, path=path)
