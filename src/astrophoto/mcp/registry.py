"""Assemble the domains of a single listener without opening storage."""

from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING, Protocol

from ..schemas.schema_models import ProtocolInputModel
from .discovery import PublicOperationCatalog, PublicOperationDefinition

if TYPE_CHECKING:
    from ..app import AstroPhotoApplication
    from ..services import LibraryServiceRegistry


class OperationDomainProvider(Protocol):
    """Structural contract for one MCP operation domain module."""

    OPERATION_CATEGORY_NAME: str
    OPERATION_DESCRIPTION_TEXT: str

    def build_domain_operations(
        self, application_runtime_owner: "AstroPhotoApplication[LibraryServiceRegistry]"
    ) -> Sequence[PublicOperationDefinition[ProtocolInputModel]]:
        """Declare operations exposed by this domain."""
        ...


def build_domain_catalog(
    application_runtime_owner: "AstroPhotoApplication[LibraryServiceRegistry]",
    operation_domain_modules: Iterable[OperationDomainProvider],
) -> PublicOperationCatalog:
    """Validate operation ownership and assemble one public catalog.

    Args:
        application_runtime_owner: Application runtime owning the domain operations.
        operation_domain_modules: Domain providers contributing declared operations.

    Returns:
        Public catalog with validated category ownership.
    """
    public_category_descriptions: dict[str, str] = {}
    declared_operation_definitions: list[PublicOperationDefinition[ProtocolInputModel]] = []
    for operation_domain_module in operation_domain_modules:
        public_category_name = operation_domain_module.OPERATION_CATEGORY_NAME
        if not public_category_name.strip() or public_category_name in public_category_descriptions:
            raise ValueError(f"Empty or duplicate category: {public_category_name}")
        public_category_descriptions[public_category_name] = operation_domain_module.OPERATION_DESCRIPTION_TEXT
        for declared_operation_definition in operation_domain_module.build_domain_operations(application_runtime_owner):
            if declared_operation_definition.operation_category_name != public_category_name:
                raise ValueError(f"Operation belongs to another category: {declared_operation_definition.public_operation_name}")
            declared_operation_definitions.append(declared_operation_definition)
    return PublicOperationCatalog(
        public_category_descriptions,
        declared_operation_definitions,
        library_instance_identifier_provider=lambda: application_runtime_owner.library_storage_manager.library_instance_identifier,
    )


def build_operation_catalog(
    application_runtime_owner: "AstroPhotoApplication[LibraryServiceRegistry]",
) -> PublicOperationCatalog:
    """Assemble the public catalog for the application's available MCP domains.

    Args:
        application_runtime_owner: Application runtime whose domains are discovered.

    Returns:
        Assembled public catalog for the listener.
    """
    if not application_runtime_owner.is_production_services_enabled:
        return build_domain_catalog(application_runtime_owner, ())
    from .operations import assets, equipment, node_preview, workflow

    operation_domain_modules: list[OperationDomainProvider] = [equipment, assets]
    if application_runtime_owner.workflow_router_service:
        operation_domain_modules.extend((workflow, node_preview))
    return build_domain_catalog(application_runtime_owner, operation_domain_modules)
