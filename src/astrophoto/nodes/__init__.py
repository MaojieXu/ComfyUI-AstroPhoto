"""Host-independent node authoring API."""

from ..core.constants import NODE_SDK_VERSION
from .context import ImageSourceContext, NodeExecutionContext, ResourceNodeContext
from .declarations.components import (
    ChoiceSelectControl,
    NodeComponentDescriptor,
    NodeControlComponent,
    NodePreviewComponent,
    NumberFieldControlComponent,
    PointSelectorControl,
    RectangleSelectorControl,
    RegionGroupSelectorControl,
    SliderControlComponent,
    ToggleControlComponent,
)
from .declarations.definition import (
    BatchExecutionPolicy,
    HostNodeDefinition,
    NodeResourceActionKind,
    resolve_node_components,
)
from .declarations.locales import LocalizedTextValue
from .declarations.parameters import (
    NodeParameterDescriptor,
    NodeResourceControlKind,
    RectangleGeometryValue,
    SampleRegionRecord,
    SamplingPointValues,
    SamplingRegionValues,
)
from .declarations.ports import NodeInputPort, NodeOutputPort
from .i18n import load_localized_node_catalog
from .registration import (
    ExternalProgramDefinition,
    NodeRegistrationRecord,
    SoftwareBundleDefinition,
    SoftwareSettingDefinition,
    SoftwareSettingValue,
    register_software_bundles,
)
from .template import (
    COMFY_IMAGE_TYPE,
    IMAGE_OR_SEQUENCE_TYPE,
    IMAGE_PATH_TYPE,
    SEQUENCE_PATH_TYPE,
    FrameInputDefinition,
    FrameOutputDefinition,
    FramePointSelectionDefinition,
    FramePreviewPolicy,
    NodeParameterFactory,
    create_frame_definition,
)

__all__ = [
    "COMFY_IMAGE_TYPE",
    "IMAGE_OR_SEQUENCE_TYPE",
    "IMAGE_PATH_TYPE",
    "SEQUENCE_PATH_TYPE",
    "FrameInputDefinition",
    "FrameOutputDefinition",
    "FramePointSelectionDefinition",
    "FramePreviewPolicy",
    "NodeParameterFactory",
    "create_frame_definition",
    "ImageSourceContext",
    "ResourceNodeContext",
    "NODE_SDK_VERSION",
    "BatchExecutionPolicy",
    "ChoiceSelectControl",
    "ExternalProgramDefinition",
    "HostNodeDefinition",
    "LocalizedTextValue",
    "NodeComponentDescriptor",
    "NodeControlComponent",
    "NodeExecutionContext",
    "NodeInputPort",
    "NodeOutputPort",
    "NodeParameterDescriptor",
    "NodePreviewComponent",
    "NodeRegistrationRecord",
    "NodeResourceActionKind",
    "NodeResourceControlKind",
    "NumberFieldControlComponent",
    "PointSelectorControl",
    "RectangleGeometryValue",
    "RectangleSelectorControl",
    "RegionGroupSelectorControl",
    "SampleRegionRecord",
    "SamplingPointValues",
    "SamplingRegionValues",
    "SliderControlComponent",
    "SoftwareBundleDefinition",
    "SoftwareSettingDefinition",
    "SoftwareSettingValue",
    "ToggleControlComponent",
    "load_localized_node_catalog",
    "register_software_bundles",
    "resolve_node_components",
]
