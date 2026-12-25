"""Provide isolated equipment service fixtures for integration tests."""

from types import SimpleNamespace

import pytest

from astrophoto.database.models import EquipmentProfileRecord
from astrophoto.schemas.equipment import EquipmentProfileCreateInput
from astrophoto.schemas.equipment_setup import (
    EquipmentSetupCreateInput,
    EquipmentSetupPatchInput,
)
from astrophoto.services.equipment.devices import EquipmentProfileService
from astrophoto.services.equipment.setups import EquipmentSetupService
from astrophoto.services.equipment.tokens import EquipmentTokenCodec


@pytest.fixture
def equipment_domain_services(isolated_transaction_manager):
    """Build both equipment services over one token codec and database.

    Args:
        isolated_transaction_manager: Shared isolated database transaction manager.

    Returns:
        Namespace holding the equipment profile and setup services.
    """
    equipment_token_codec = EquipmentTokenCodec("test-runtime", isolated_transaction_manager.library_instance_id)
    return SimpleNamespace(
        equipment_profile_service=EquipmentProfileService(isolated_transaction_manager, equipment_token_codec),
        equipment_setup_service=EquipmentSetupService(isolated_transaction_manager, equipment_token_codec),
    )


@pytest.fixture
def equipment_profile_service(equipment_domain_services):
    """Expose the shared device-profile service fixture.

    Args:
        equipment_domain_services: Shared equipment service namespace.

    Returns:
        Equipment profile service bound to the isolated database.
    """
    return equipment_domain_services.equipment_profile_service


@pytest.fixture
def equipment_setup_service(equipment_domain_services):
    """Expose the shared setup-profile service fixture.

    Args:
        equipment_domain_services: Shared equipment service namespace.

    Returns:
        Equipment setup service bound to the isolated database.
    """
    return equipment_domain_services.equipment_setup_service


@pytest.fixture
def primary_camera_profile(equipment_profile_service, committed_change_scopes):
    """Create one committed camera profile and clear its setup notification.

    Args:
        equipment_profile_service: Service used to create the camera profile.
        committed_change_scopes: Recorded change scopes reset for the test.

    Returns:
        Committed camera profile detail used by dependent fixtures.
    """
    created_equipment_profile = equipment_profile_service.create_equipment_profile(
        EquipmentProfileCreateInput(
            name="Main",
            product_name="ASI2600",
            equipment_type="camera",
            specifications={"cfa_pattern": "Mono"},
        )
    ).confirmed_write_result
    committed_change_scopes.clear()
    return created_equipment_profile


@pytest.fixture
def create_attached_setup(equipment_setup_service, committed_change_scopes):
    """Return a factory that creates one camera-attached setup profile.

    Args:
        equipment_setup_service: Service used to write the setup profile.
        committed_change_scopes: Recorded change scopes reset after creation.

    Returns:
        Factory accepting a camera resource ID and optional profile values.
    """

    def attach_setup_profile(
        camera_resource_id,
        *,
        display_profile_name="Night",
        requested_profile_status="active",
    ):
        """Create and optionally deactivate a setup attached to one camera.

        Args:
            camera_resource_id: Identifier of the camera member profile.
            display_profile_name: Display name assigned to the new setup.
            requested_profile_status: Status requested after setup creation.

        Returns:
            Numeric identifier of the committed setup profile.
        """
        created_setup_profile = equipment_setup_service.create_setup_profile(
            EquipmentSetupCreateInput(name=display_profile_name, camera_id=camera_resource_id)
        ).confirmed_write_result
        if requested_profile_status == "inactive":
            equipment_setup_service.update_setup_profile(
                created_setup_profile.equipment_profile_identifier,
                EquipmentSetupPatchInput(
                    expected_version=created_setup_profile.profile_row_version,
                    status=requested_profile_status,
                ),
            )
        committed_change_scopes.clear()
        return created_setup_profile.equipment_profile_identifier

    return attach_setup_profile


@pytest.fixture
def setup_creation_input(equipment_profile_service, primary_camera_profile, committed_change_scopes):
    """Build a complete setup input with one profile of every required role.

    Args:
        equipment_profile_service: Service used to create member profiles.
        primary_camera_profile: Existing camera profile attached to the setup.
        committed_change_scopes: Recorded change scopes reset after creation.

    Returns:
        Setup creation input containing active equipment for every required role.
    """

    def create_member_profile(created_equipment_type, profile_display_name):
        """Create one committed role member and return its numeric ID.

        Args:
            created_equipment_type: Equipment role assigned to the member profile.
            profile_display_name: Display name assigned to the member profile.

        Returns:
            Numeric identifier of the committed equipment profile.
        """
        return equipment_profile_service.create_equipment_profile(
            EquipmentProfileCreateInput(
                equipment_type=created_equipment_type,
                name=profile_display_name,
                product_name=profile_display_name,
            )
        ).confirmed_write_result.equipment_profile_identifier

    setup_profile_input = EquipmentSetupCreateInput(
        name="Night",
        camera_id=primary_camera_profile.equipment_profile_identifier,
        primary_optics_id=create_member_profile("primary_optics", "FRA500"),
        optical_accessory_ids=[
            create_member_profile("optical_accessory", "A"),
            create_member_profile("optical_accessory", "B"),
        ],
        filter_ids=[
            create_member_profile("filter", "Ha"),
            create_member_profile("filter", "SII"),
        ],
        other_ids=[
            create_member_profile("other", "Wheel"),
            create_member_profile("other", "Focus"),
        ],
    )
    committed_change_scopes.clear()
    return setup_profile_input


@pytest.fixture
def mark_profile_used(isolated_transaction_manager):
    """Return a helper that marks one profile as historically captured.

    Args:
        isolated_transaction_manager: Transaction manager used for the marker write.

    Returns:
        Helper accepting a resource identifier and profile model type.
    """

    # Simulate the persistent marker until the asset domain writes it.
    def apply_usage_marker(
        equipment_resource_id,
        *,
        profile_model_type=EquipmentProfileRecord,
    ):
        """Set the historical use timestamp through a real write transaction.

        Args:
            equipment_resource_id: Identifier of the profile to mark as used.
            profile_model_type: ORM model type resolved for the profile identifier.
        """
        with isolated_transaction_manager.open_write_transaction() as database_write_transaction:
            database_write_transaction.database_write_session.get(
                profile_model_type, equipment_resource_id
            ).first_used_at_utc = "2026-12-18T09:00:00.000000Z"

    return apply_usage_marker
