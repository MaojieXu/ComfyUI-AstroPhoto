"""Exercise naming rules on parsed snippets without importing application code."""

import ast

import pytest
from hypothesis import given, strategies
from scripts.standards.source import inspect_python_source


def collect_naming_codes(python_source_text, module_relative_path="src/astrophoto/core/assets.py"):
    """Return stable rule codes for one isolated module."""
    return [
        rule_diagnostic_record.rule for rule_diagnostic_record in inspect_python_source(module_relative_path, ast.parse(python_source_text))
    ]


@pytest.mark.parametrize(
    ("python_source_text", "expected_rule_code"),
    [
        ("import numpy as session", "NAM007"),
        ("class AssetQueryService(TypedDict): pass", "NAM031"),
        ("def is_asset_ready() -> None: pass", "NAM030"),
        ("def read_asset_image(*, asset_import_enabled=True): pass", "NAM009"),
        ("asset_import_filename: Optional[Path]", "NAM040"),
        ("def load_image(): pass", "NAM022"),
        ("def get_asset_status() -> 'bool': pass", "NAM029"),
        ("try: pass\nexcept ValueError as exc: pass", "NAM027"),
        ("from typing import override\nclass AssetImageReader(Base):\n    @override\n    def load(self): pass", "NAM023"),
        ("from io import BytesIO\nclass AssetImageReader(BytesIO):\n    def load_image(self): pass", "NAM022"),
        ("async def _load_image(): pass", "NAM028"),
        ("def load(): pass", "NAM023"),
        ("def image_source_file(): pass", "NAM021"),
        ("def frobnicate_asset_image(): pass", "NAM024"),
        ("def handle_user_data(): pass", "NAM025"),
        ("def process_input_data(): pass", "NAM025"),
        ("def get_asset_asset_status(): pass", "NAM026"),
        ("def get_cfg_status(): pass", "NAM027"),
        ("def get_asset_status() -> bool: pass", "NAM029"),
        ("def is_asset_ready() -> int: pass", "NAM030"),
        ("def execute(): pass", "NAM024"),
        ("class Session: pass", "NAM006"),
        ("class StorageDirectoryProblem(Exception): pass", "NAM012"),
        ("class StorageImageManager(Protocol): pass", "NAM032"),
        ("class AssetImageStatus(Enum):\n    ready = 0", "NAM011"),
        ("class AssetImage(Enum): pass", "NAM010"),
        ("type Name = str", "NAM013"),
        ("type AssetImageRecord[Thing] = Thing", "NAM014"),
        ("def read_asset_image(session): pass", "NAM004"),
        ("def read_asset_image():\n    session = connect()", "NAM003"),
        ("class AssetImageReader:\n    def __init__(self): self.path=Path()", "NAM033"),
        ("class AssetImageReader:\n    @property\n    def session(self): pass", "NAM033"),
        ("_LIMIT = 65536", "NAM041"),
        ("asset_file_timeout: int", "NAM041"),
        ("asset_file_payload: Path", "NAM040"),
        ("asset_source_file: BinaryIO", "NAM040"),
        ("asset_file_enabled: bool", "NAM009"),
        ("asset_file_value: list[str]", "NAM038"),
        ("asset_file_values: dict[str,AssetImageRecord]", "NAM039"),
        ("asset_file_ready: Callable", "NAM035"),
        ("asset_file_change = Event()", "NAM036"),
        ("asset_file_handle = Session()", "NAM042"),
        ("INPUT_IMAGE = NodeInputPort.create_image_input('image')", "NAM037"),
        ("print(os.getenv('DB_PORT'))", "NAM020"),
        ("logging.getLogger('x')", "NAM019"),
        ("load_image_callback=lambda session: None", "NAM004"),
        ("match image:\n    case {'x': session}: pass", "NAM003"),
        ("@override\ndef load_image(): pass", "NAM022"),
        ("class AssetFileReader:\n    @override\n    def load_image(self): pass", "NAM022"),
        ("class AssetImageReader:\n    def execute(self): pass", "NAM024"),
        ("def read_asset_image():\n    for session in sessions: pass", "NAM003"),
        ("def read_asset_image():\n    temp2 = 1", "NAM025"),
    ],
)
def test_invalid_identifier_reports_rule(python_source_text, expected_rule_code):
    assert expected_rule_code in collect_naming_codes(python_source_text)


@pytest.mark.parametrize(
    "python_source_text",
    [
        "def load_asset_image(asset_source_path: Path): pass",
        "def _read_preferences_document(): pass",
        "async def is_asset_ready() -> bool: pass",
        "class AssetImportSession: pass",
        "class AssetImageStatus(Enum):\n    READY=1",
        "class AssetImportError(Exception): pass",
        "class AssetImageReader(Protocol): pass",
        "type AssetImportRecord[T] = tuple[T,int]",
        "asset_import_session = Session()",
        "asset_records_by_identifier: dict[int,AssetImportRecord]",
        "asset_import_callback: Callable",
        "MAX_DOCUMENT_BYTES = 65_536",
        "asset_upload_timeout_seconds: float",
        "ASSET_IMAGE_INPUT = NodeInputPort.create_image_input('image')",
        "import logging\nclass RuntimeLogHandler(logging.Handler):\n    def emit(self,record): pass",
        "from typing import override\nfrom io import BytesIO\nclass AssetImageReader(BytesIO):\n    @override\n    def read(self): pass",
        "def save_asset_image():\n    for x,y in coordinates: pass",
    ],
)
def test_valid_identifier_passes_rules(python_source_text):
    assert collect_naming_codes(python_source_text) == []


@pytest.mark.parametrize(
    ("python_source_text", "expected_rule_codes"),
    [
        ("asset_image_input = NodeInputPort('image')", ["NAM005"]),
        ("ASSET_IMAGE_INPUT = NodeInputPort('image')", []),
        ("class AssetImageReader:\n    asset_image_output = NodeOutputPort('image')", ["NAM005"]),
        ("class AssetImageReader:\n    ASSET_IMAGE_OUTPUT = NodeOutputPort('image')", []),
        (
            "class AssetImageReader:\n    @classmethod\n    def create_asset_image(cls): cls.asset_image_input = NodeInputPort('image')",
            ["NAM005"],
        ),
        ("class AssetImageReader:\n    @classmethod\n    def create_asset_image(cls): cls.ASSET_IMAGE_INPUT = NodeInputPort('image')", []),
        ("def create_asset_image():\n    asset_image_input = NodeInputPort.create_image_input('image')", []),
        ("async def create_asset_image():\n    asset_image_output = NodeOutputPort.create_image_output('image')", []),
        ("def create_asset_image():\n    stretch_clip_parameter = NodeParameterDescriptor.create_float_parameter('clip')", []),
        ("def create_asset_image():\n    asset_image_definition = HostNodeDefinition()", []),
        ("def create_asset_image():\n    ASSET_IMAGE_INPUT = NodeInputPort('image')", ["NAM037"]),
        ("def create_asset_image():\n    Asset_Image_Output = NodeOutputPort('image')", ["NAM037"]),
        ("def create_asset_image():\n    image_input = NodeInputPort('image')", ["NAM037"]),
        ("def create_asset_image():\n    asset_image_label = NodeInputPort('image')", ["NAM037"]),
        ("class AssetImageReader:\n    def __init__(self): self.asset_image_input = NodeInputPort('image')", []),
        ("class AssetImageReader:\n    def __init__(self): self.ASSET_IMAGE_INPUT = NodeInputPort('image')", ["NAM037"]),
    ],
)
def test_node_declarations_distinguish_constants_from_runtime_bindings(python_source_text, expected_rule_codes):
    """Check node roles in both scopes without requiring uppercase local variables."""
    assert collect_naming_codes(python_source_text) == expected_rule_codes


@pytest.mark.parametrize(
    ("python_source_text", "expected_rule_codes"),
    [
        ("try: pass\nexcept ValueError as image_interval_error: pass", []),
        ("try: pass\nexcept* Exception as read_timeout_errors: pass", []),
        ("import pytest\nwith pytest.raises(ValueError) as image_interval_error: pass", []),
        ("import pytest as test_framework_module\nwith test_framework_module.raises(IndexError) as image_interval_error: pass", []),
        ("from pytest import raises as expect_value_error\nwith expect_value_error(ValueError) as image_interval_error: pass", []),
        ("import pytest\nwith pytest.RaisesGroup(ValueError) as read_timeout_errors: pass", []),
        ("from pytest import RaisesExc\nwith RaisesExc(TimeoutError) as read_timeout_error: pass", []),
        ("from .pytest import raises\nwith raises(ValueError) as read_timeout_error: pass", ["NAM041"]),
        ("import pytest\nwith pytest.raises(ValueError) as exc: pass", ["NAM027"]),
        ("import pytest\nwith pytest.raises(ValueError) as failure: pass", ["NAM003"]),
        ("with pytest.raises(ValueError) as image_interval_error: pass", ["NAM041"]),
        ("with unrelated.raises(ValueError) as image_interval_error: pass", ["NAM041"]),
        (
            "import pytest as test_framework_module\ndef read_asset_image(test_framework_module):\n"
            "    with test_framework_module.raises(ValueError) as image_interval_error: pass",
            ["NAM041"],
        ),
        ("def read_asset_image():\n    image_interval_error = 1.5", ["NAM041"]),
        ("def read_asset_image():\n    request_timeout_seconds = 1.5", []),
        ("with poll_timer() as request_poll_interval: pass", ["NAM041"]),
    ],
)
def test_exception_bindings_are_not_measured_intervals(python_source_text, expected_rule_codes):
    """Keep ordinary binding checks while separating exception information from elapsed time."""
    assert collect_naming_codes(python_source_text) == expected_rule_codes


@pytest.mark.parametrize(
    ("augmented_assignment_source", "expected_rule_code"),
    [
        ("|= asset_record is None", None),
        ("&= asset_record is not None", None),
        ("^= asset_record in candidates", None),
        ("|= not candidates", None),
        ("&= True", None),
        ("|= is_source_missing", None),
        ("|= 1", "NAM041"),
        ("+= True", "NAM041"),
        ("|= unknown_mask", "NAM041"),
        ("|= source_pixel_array > 0", "NAM041"),
    ],
)
def test_boolean_update_preserves_only_proven_predicates(augmented_assignment_source, expected_rule_code):
    """Bitwise updates keep a boolean role only when both operands are boolean."""
    function_source_text = (
        "import numpy\n"
        "def read_asset_image(is_source_missing: bool, source_pixel_array: numpy.ndarray):\n"
        "    has_unknown_file_size = False\n"
        f"    has_unknown_file_size {augmented_assignment_source}\n"
    )
    source_rule_diagnostics = inspect_python_source("src/library/assets.py", ast.parse(function_source_text))
    assert [
        (rule_diagnostic_record.rule, rule_diagnostic_record.line, rule_diagnostic_record.symbol, rule_diagnostic_record.evidence)
        for rule_diagnostic_record in source_rule_diagnostics
    ] == ([(expected_rule_code, 4, "read_asset_image.has_unknown_file_size", "E0")] if expected_rule_code else [])


@pytest.mark.parametrize(
    ("bitwise_predicate_expression", "expected_rule_codes"),
    [
        ("False | (source is None)", ["NAM009"]),
        ("(source not in items) & True", ["NAM009"]),
        ("False ^ 1", []),
        ("False | unknown_mask", []),
    ],
)
def test_bitwise_predicate_requires_boolean_name(bitwise_predicate_expression, expected_rule_codes):
    """Reject a missing predicate on known boolean combinations without assuming mask types."""
    function_source_text = f"def read_asset_image():\n    asset_import_state = {bitwise_predicate_expression}"
    assert collect_naming_codes(function_source_text) == expected_rule_codes


@pytest.mark.parametrize(
    "file_input_annotation,file_parameter_name,expected_rule_codes",
    [
        ("Path | BinaryIO", "media_path_or_stream", []),
        ("BinaryIO | Path", "source_stream_or_path", []),
        ("Path | BinaryIO", "media_source_path", ["NAM040"]),
        ("BinaryIO | Path", "media_source_stream", ["NAM040"]),
        ("Union[Path, BinaryIO]", "media_source_key", ["NAM040"]),
        ("Path | BinaryIO | None", "media_source_path", ["NAM040"]),
        ("Optional[BinaryIO | Path]", "media_path_or_stream", []),
        ("Annotated[Path | BinaryIO, 'upload']", "media_source_stream", ["NAM040"]),
        ("'Path | BinaryIO'", "media_source_path", ["NAM040"]),
        ("'Path | BinaryIO'", "media_stream_or_path", []),
        ("'Path |'", "media_source_path", []),
        ("pathlib.Path | typing.IO[bytes]", "media_source_stream", ["NAM040"]),
        ("BinaryIO | 'Path'", "media_source_stream", ["NAM040"]),
        ("Optional[Path]", "media_source_stream", ["NAM040", "SEM003"]),
        ("BinaryIO | None", "media_source_path", ["NAM040"]),
        ("list[Path | BinaryIO]", "media_input_sources", []),
    ],
)
def test_file_input_union_checks_both_resource_roles(file_input_annotation, file_parameter_name, expected_rule_codes):
    """Recognize both resource roles regardless of their order in a union."""
    function_source_text = f"def read_asset_image({file_parameter_name}: {file_input_annotation}): pass"
    assert sorted(collect_naming_codes(function_source_text)) == expected_rule_codes


def test_file_input_union_resolves_imports_and_shadowing():
    """Inspect aliases only while they still designate filesystem and stream types."""
    function_source_text = (
        "from pathlib import Path as MediaFilePath\n"
        "from typing import BinaryIO as MediaInputStream\n"
        "def read_asset_image(media_source_path: MediaFilePath | MediaInputStream): pass\n"
    )
    assert collect_naming_codes(function_source_text) == ["NAM040"]
    shadowed_type_source = (
        "from pathlib import Path\n"
        "from typing import BinaryIO as MediaInputStream\n"
        "class MediaInputStream: pass\n"
        "def read_asset_image(media_source_path: Path | MediaInputStream): pass\n"
    )
    assert collect_naming_codes(shadowed_type_source) == []


@pytest.mark.parametrize(
    "python_source_text",
    [
        (
            "from comfy_api.latest import io\n"
            "class AssetImportNode(io.ComfyNode):\n"
            "    def define_schema(self): pass\n"
            "    def fingerprint_inputs(self): pass\n"
            "    def execute(self): pass\n"
        ),
        ("from fastmcp.server.middleware import Middleware\nclass AssetImportFilter(Middleware):\n    def on_call_tool(self): pass\n"),
        ("from fastmcp.tools import Tool\nclass AssetImportProvider(Tool):\n    def run(self): pass\n"),
        ("import uvicorn\nclass AssetImportConfig(uvicorn.Config):\n    def configure_logging(self): pass\n"),
        (
            "import uvicorn\n"
            "class AssetImportServer(uvicorn.Server):\n"
            "    def startup(self): pass\n"
            "    def serve(self): pass\n"
            "    def capture_signals(self): pass\n"
        ),
    ],
)
def test_registered_framework_methods_bypass_naming_rules(python_source_text):
    assert collect_naming_codes(python_source_text) == []


@pytest.mark.parametrize(
    ("registered_method_name", "expected_rule_code"),
    [
        ("define_schema", "NAM024"),
        ("fingerprint_inputs", "NAM024"),
        ("execute", "NAM024"),
        ("on_call_tool", "NAM024"),
        ("run", "NAM023"),
        ("configure_logging", "NAM022"),
        ("startup", "NAM024"),
        ("serve", "NAM024"),
        ("capture_signals", "NAM022"),
    ],
)
def test_nonmatching_base_rejects_registered_method_names(registered_method_name, expected_rule_code):
    python_source_text = f"class AssetImportProcessor(object):\n    def {registered_method_name}(self): pass\n"
    assert collect_naming_codes(python_source_text) == [expected_rule_code]


def test_registered_interface_methods_do_not_exempt_other_members():
    python_source_text = (
        "import uvicorn\n"
        "class AssetImportServer(uvicorn.Server):\n"
        "    def startup(self): pass\n"
        "    def stop_accepting(self): pass\n"
        "    def build(self, session): pass\n"
    )
    assert collect_naming_codes(python_source_text) == ["NAM022", "NAM023", "NAM004"]


def test_registered_interface_methods_do_not_exempt_class_names():
    python_source_text = "from fastmcp.tools import Tool\nclass AssetHandler(Tool):\n    def run(self): pass\n"
    assert collect_naming_codes(python_source_text) == ["NAM006"]


def test_project_callback_registration_preserves_checks():
    node_module_path = "src/astrophoto_software/siril/nodes/stretch.py"
    node_source_text = "def execute(): pass"
    assert collect_naming_codes(node_source_text, node_module_path)
    assert collect_naming_codes(node_source_text + "\nAUTO_STRETCH_DEFINITION=HostNodeDefinition(backend=execute)", node_module_path) == [
        "NAM024"
    ]


def test_external_override_checks_user_bindings():
    python_source_text = (
        "from io import BufferedWriter as AssetStreamWriter\n"
        "class PreviewStreamWriter(AssetStreamWriter):\n"
        "    def write(self, data):\n"
        "        session = connect()\n"
    )
    assert collect_naming_codes(python_source_text) == ["NAM004", "NAM003"]
    shadowed_class_source = python_source_text.replace("class Preview", "AssetStreamWriter = fake\nclass Preview")
    assert "NAM023" in collect_naming_codes(shadowed_class_source)


def test_fixture_name_requires_context():
    assert "NAM034" in collect_naming_codes("@pytest.fixture\ndef session(): pass", "tests/unit/test_assets.py")


def test_file_domain_requires_responsibility():
    assert collect_naming_codes("", "src/astrophoto/common/helpers.py") == ["NAM017", "NAM015"]


@given(
    strategies.sampled_from(["load", "fetch", "read", "get"]),
    strategies.sampled_from(["asset", "session", "document", "image"]),
    strategies.booleans(),
)
def test_two_terms_always_rejected(registered_action_name, asset_object_name, is_private_binding):
    function_source_text = f"def {'_' if is_private_binding else ''}{registered_action_name}_{asset_object_name}(): pass"
    assert collect_naming_codes(function_source_text) == ["NAM028" if is_private_binding else "NAM022"]


@pytest.mark.parametrize(
    "python_source_text,module_relative_path,expected_rule_code,expected_symbol_name,expected_line_number",
    [
        ("def loadAsset(): pass", "src/library/assets.py", "NAM001", "loadAsset", 1),
        ("class AssetImageReader:\n    def loadAsset(self): pass", "src/library/assets.py", "NAM002", "AssetImageReader.loadAsset", 2),
        ("asset_file_limit = 5", "src/library/assets.py", "NAM005", "asset_file_limit", 1),
        ("asset_image_input = NodeInputPort.create_image_input('image')", "src/library/assets.py", "NAM005", "asset_image_input", 1),
        ("class _bad_reader: pass", "src/library/assets.py", "NAM008", "_bad_reader", 1),
        ("", "src/BadPackage/assets.py", "NAM016", "BadPackage", 1),
        ("def test_assets(): pass", "tests/unit/test_assets.py", "NAM018", "test_assets", 1),
        ("source_destination_path: str", "src/library/assets.py", "NAM043", "source_destination_path", 1),
    ],
)
def test_declaration_diagnostic_identifies_invalid_symbol(
    python_source_text, module_relative_path, expected_rule_code, expected_symbol_name, expected_line_number
):
    naming_rule_diagnostics = inspect_python_source(module_relative_path, ast.parse(python_source_text))
    assert [
        (reported_rule_diagnostic.rule, reported_rule_diagnostic.symbol, reported_rule_diagnostic.line, reported_rule_diagnostic.evidence)
        for reported_rule_diagnostic in naming_rule_diagnostics
    ] == [(expected_rule_code, expected_symbol_name, expected_line_number, "E0")]
