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
