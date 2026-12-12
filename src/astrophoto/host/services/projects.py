"""Project trees and asset references shared by the HTTP routes and the MCP tools."""

from pydantic import TypeAdapter, ValidationError

from ...api.contract import IdPath
from ...assets.projects import schemas as project_schemas
from ...assets.projects import service as project_service
from ...core.errors import FailureEvidence, StorageError

_PROJECT_QUERY = TypeAdapter(project_schemas.ProjectQuery)


class ProjectCalls:
    """Read and write project trees through this host's live services."""

    def __init__(self, services):
        self.services = services

    async def project_read(self, instance_id, query, *, project_id=None):
        """Return one page of projects or one view of a single project."""
        if project_id is None:
            call = _query(query)
            return await self.services._invoke(
                instance_id, lambda storage: project_service.read_projects(storage, call),
                response_model=(project_schemas.ProjectView if isinstance(call, project_schemas.NamedProjectQuery)
                                else project_schemas.ProjectPage))
        path = _body(IdPath, {"id": project_id}, "path")
        call = _body(project_schemas.ProjectViewQuery, query, "query")
        return await self.services._invoke(
            instance_id, lambda storage: project_service.read_project(storage, path.id, call),
            response_model=project_schemas.ProjectView)

    async def project_create(self, instance_id, body):
        """Create one project."""
        call = _body(project_schemas.CreateProject, body)
        return await self.services._invoke(
            instance_id, lambda storage: project_service.save_project(storage, call),
            response_model=project_schemas.ProjectRecord)

    async def project_update(self, instance_id, project_id, body):
        """Update one project with the revision the caller last read."""
        path = _body(IdPath, {"id": project_id}, "path")
        call = _body(project_schemas.UpdateProject, body)
        return await self.services._invoke(
            instance_id, lambda storage: project_service.save_project(storage, call, path.id),
            response_model=project_schemas.ProjectRecord)

    async def project_add_folders(self, instance_id, project_id, body):
        """Create the requested logical folders and their missing parents."""
        path = _body(IdPath, {"id": project_id}, "path")
        call = _body(project_schemas.CreateFolders, body)
        return await self.services._invoke(
            instance_id, lambda storage: project_service.add_folders(storage, path.id, call),
            response_model=project_schemas.Nodes)

    async def project_add_references(self, instance_id, project_id, body):
        """Add library assets to one logical folder."""
        path = _body(IdPath, {"id": project_id}, "path")
        call = _body(project_schemas.AddReferences, body)
        return await self.services._invoke(
            instance_id, lambda storage: project_service.add_references(storage, path.id, call),
            response_model=project_schemas.Nodes)

    async def project_update_node(self, instance_id, project_id, node_id, body):
        """Rename or move one logical node."""
        path = _body(project_schemas.NodePath, {"id": project_id, "node_id": node_id}, "path")
        call = _body(project_schemas.UpdateNode, body)
        return await self.services._invoke(
            instance_id, lambda storage: project_service.save_node(storage, path.id, call, path.node_id),
            response_model=project_schemas.ProjectNode)

    async def project_remove(self, instance_id, project_id, node_id, expected_impact):
        """Remove one project or logical node with the token its impact issued."""
        if node_id is None:
            identifier = _body(IdPath, {"id": project_id}, "path")
        else:
            identifier = _body(project_schemas.NodePath, {"id": project_id, "node_id": node_id}, "path")
        token = _body(project_schemas.DeleteRequest, {"expected_impact": expected_impact}).expected_impact
        return await self.services._invoke(
            instance_id, lambda storage: project_service.remove(storage, identifier.id, node_id, token),
            response_model=project_schemas.Removal)


def _query(values):
    """Resolve one project list or named-project query into its declared variant."""
    try:
        return _PROJECT_QUERY.validate_python(values)
    except ValidationError as exc:
        # NamedProjectQuery declares every field of both query variants.
        raise _invalid(exc, project_schemas.NamedProjectQuery.model_fields, "query") from None


def _body(model, values, location="body"):
    try:
        return model.model_validate(values)
    except ValidationError as exc:
        raise _invalid(exc, model.model_fields, location) from None


def _invalid(exc, fields, location):
    error = exc.errors(include_url=False, include_input=False)[0]
    details = {"location": location, "validation_type": error["type"]}
    field = error["loc"][0] if error["loc"] else None
    if isinstance(field, str) and field in fields:
        details["field"] = field
    return StorageError("INVALID_REQUEST", details=details,
                        diagnostic=FailureEvidence("validate_input", "validate_input"))
