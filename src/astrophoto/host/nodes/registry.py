"""Assemble the nodes enabled for this host before application startup."""

from comfy_api.latest import io

from ...app import AstroPhotoApplication
from ...nodes import SoftwareBundleDefinition, register_software_bundles
from .factory import build_host_node_adapter
from .preview import build_preview_target_node


def load_host_node_types(
    bound_application_instance: AstroPhotoApplication[object],
    *,
    core_node_bundle: SoftwareBundleDefinition | None = None,
    installed_software_bundles: tuple[SoftwareBundleDefinition, ...] | None = None,
) -> tuple[type[io.ComfyNode], ...]:
    """Assemble public software and trusted resources, or the isolated IMAGE catalog.

    Args:
        bound_application_instance: Application receiving the declared node types.
        core_node_bundle: Core software bundle included on trusted hosts.
        installed_software_bundles: Installed software bundles for non-demo hosts.

    Returns:
        Native ComfyUI node classes enabled for the current host.
    """
    if bound_application_instance.is_image_demo_enabled:
        from astrophoto_software.image_demo import load_image_bundles

        source_software_bundle, siril_external_bundle = load_image_bundles()
        registered_node_entries = register_software_bundles(source_software_bundle, siril_external_bundle)
        bound_application_instance.software_registry_service.register_software_bundles(
            (siril_external_bundle,),
            registered_node_entries,
        )
        if not bound_application_instance.software_registry_service.is_software_enabled(
            siril_external_bundle
        ):
            bound_application_instance.registered_node_types = frozenset()
            return ()
        bound_application_instance.registered_node_types = frozenset(
            registered_node_entry.declared_node_definition.node_type_identifier
            for registered_node_entry in registered_node_entries
        )
        return (
            *(
                build_host_node_adapter(bound_application_instance, registered_node_entry)
                for registered_node_entry in registered_node_entries
            ),
            build_preview_target_node(bound_application_instance),
        )

    if core_node_bundle is None:
        from astrophoto_software.basic_nodes.nodes.resources.bundle import CORE_RESOURCE_BUNDLE

        core_node_bundle = CORE_RESOURCE_BUNDLE
    if installed_software_bundles is None:
        from astrophoto_software.registry import collect_installed_bundles

        installed_software_bundles = collect_installed_bundles()

    configured_software_bundles = (
        (core_node_bundle, *installed_software_bundles)
        if bound_application_instance.application_runtime_context.is_trusted_local_host
        else installed_software_bundles
    )
    registered_node_catalog = register_software_bundles(*configured_software_bundles)
    core_node_entries = tuple(
        registered_node_entry
        for registered_node_entry in registered_node_catalog
        if registered_node_entry.software_bundle_definition is core_node_bundle
    )
    installed_node_entries = tuple(
        registered_node_entry
        for registered_node_entry in registered_node_catalog
        if registered_node_entry.software_bundle_definition is not core_node_bundle
    )
    host_node_classes = [
        build_host_node_adapter(bound_application_instance, registered_node_entry) for registered_node_entry in core_node_entries
    ]
    if core_node_entries:
        host_node_classes.append(build_preview_target_node())
    bound_application_instance.software_registry_service.register_software_bundles(
        installed_software_bundles,
        installed_node_entries,
    )
    host_node_classes.extend(
        build_host_node_adapter(bound_application_instance, registered_node_entry) for registered_node_entry in installed_node_entries
    )
    bound_application_instance.registered_node_types = frozenset(
        registered_node_entry.declared_node_definition.node_type_identifier
        for registered_node_entry in registered_node_catalog
    )
    return tuple(host_node_classes)
