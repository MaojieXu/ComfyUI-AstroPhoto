"""Exercise static declaration checks without loading business modules."""

import ast
import json

import pytest
from scripts import check_standards
from scripts.standards.source import inspect_python_source


@pytest.mark.parametrize(
    "python_source_text,expected_rule_code,expected_symbol_name,expected_evidence_level",
    [
        ("class AssetQueryModel:\n    __tablename__ = 'assets'", "DBN001", "AssetQueryModel", "E0"),
        ("class AssetQueryRecord:\n    __tablename__ = 'assets'\n    BadColumn: Mapped[str]", "DBN002", "BadColumn", "E0"),
        ("class AssetQueryRecord:\n    __tablename__ = 'BadTable'", "DBN002", "BadTable", "E0"),
        ("class AssetQueryRecord:\n    __tablename__ = 'a" + "b" * 63 + "'", "DBN002", "a" + "b" * 63, "E0"),
        (
            "class AssetQueryRecord:\n    __tablename__ = 'assets'\n    media_asset_name = mapped_column('asset_name')",
            "DBN003",
            "media_asset_name",
            "E1",
        ),
        (
            "class AssetQueryRecord:\n    __tablename__ = 'assets'\n    __table_args__ = (Index('uq_assets_name', 'name', unique=True),)",
            "DBN004",
            "uq_assets_name",
            "E1",
        ),
        (
            "class AssetQueryRecord:\n    __tablename__ = 'assets'\n    __table_args__ = (UniqueConstraint('name', name='ux_assets_name'),)",
            "DBN004",
            "ux_assets_name",
            "E1",
        ),
        (
            "class AssetQueryRecord:\n    __tablename__ = 'assets'\n    __table_args__ = (Index('ix_assets_name', 'a'), Index('ix_assets_name', 'b'))",
            "DBN005",
            "ix_assets_name",
            "E0",
        ),
        ("from typing import NewType\nAssetImageId = NewType('AssetFileId', int)", "TYP001", "AssetImageId", "E0"),
        ("from typing import Annotated\nBAD_FIELD = Annotated[str, field]\nasset_file_name: BAD_FIELD", "TYP002", "BAD_FIELD", "E1"),
        ("from typing import TypeVar as Parameter\nWrong = Parameter('Wrong')", "NAM014", "Wrong", "E0"),
        ("from typing import TypedDict\nAssetImageRecord = TypedDict('AssetImageRecord', {'BadField': int})", "TYP003", "BadField", "E0"),
        (
            "from typing import NamedTuple\nAssetImageRecord = NamedTuple('AssetImageRecord', [('BadField', str)])",
            "TYP003",
            "BadField",
            "E0",
        ),
        ("def get_asset_status(): return True", "NAM029", "get_asset_status", "E0"),
        ("asset_name_match = current_name == requested_name", "NAM009", "asset_name_match", "E0"),
        ("from pathlib import Path\nasset_file_check = Path('file').exists()", "NAM009", "asset_file_check", "E0"),
        ("from sqlalchemy import select\nselect = local_query\nasset_file_check = select().exists()", "NAM009", "asset_file_check", "E0"),
        ("asset_file_check = other.select().where(True).exists()", "NAM009", "asset_file_check", "E0"),
        ("asset_file_check = all(asset_records)", "NAM009", "asset_file_check", "E0"),
        ("asset_file_check = other.execute(other.select()).all()", "NAM009", "asset_file_check", "E0"),
        (
            "from sqlalchemy import select\nselect = query\nasset_file_check = session.execute(select()).all()",
            "NAM009",
            "asset_file_check",
            "E0",
        ),
        ("import numpy\nasset_file_check = numpy.ones(2).all()", "NAM009", "asset_file_check", "E0"),
        ("import numpy\nimage_pixel_check = numpy.ones(2).any(axis=0)", "NAM009", "image_pixel_check", "E0"),
        ("import numpy\nimage_pixel_check = numpy.ones((2, 3)).all(axis=(0, 1))", "NAM009", "image_pixel_check", "E0"),
        ("import numpy\nimage_pixel_check = numpy.isfinite(pixels).any(axis=None)", "NAM009", "image_pixel_check", "E0"),
        ("import numpy\nimage_pixel_check = numpy.zeros((3, 4)).all(0).any(0)", "NAM009", "image_pixel_check", "E0"),
        ("import numpy\nimage_pixel_check = numpy.ones((2, 3)).ravel().all(-1)", "NAM009", "image_pixel_check", "E0"),
        ("import numpy\nimage_pixel_check = numpy.ones((2, 3)).reshape(6).all(0)", "NAM009", "image_pixel_check", "E0"),
        ("import numpy\nnumpy = replacement\nimage_pixel_check = numpy.isnan(pixels).any(axis=0)", "NAM009", "image_pixel_check", "E0"),
        ("image_pixel_check = custom_filter.any(axis=0)", "NAM009", "image_pixel_check", "E0"),
        (
            "from numpy import any as check_image_pixels\nimage_pixel_check = check_image_pixels(pixels)",
            "NAM009",
            "image_pixel_check",
            "E0",
        ),
        ("import numpy\nimage_pixel_check = numpy.array([1, 2]).any(axis=0)", "NAM009", "image_pixel_check", "E0"),
        ("import numpy\nimage_pixel_check = numpy.isfinite(1).all(axis=0)", "NAM009", "image_pixel_check", "E0"),
        ("import numpy\nimage_pixel_check = numpy.ones((2, 2)).reshape(-1).all(axis=0)", "NAM009", "image_pixel_check", "E0"),
        ("import numpy\nimage_pixel_check = numpy.any([1, 2], 0)", "NAM009", "image_pixel_check", "E0"),
        ("import numpy\nimage_pixel_tensor = numpy.asarray([[1, 2]]).any(0)", "ARR001", "image_pixel_tensor", "E1"),
        ("import numpy\nimage_pixel_tensor = numpy.ones((2, 3)).all(0)", "ARR001", "image_pixel_tensor", "E1"),
        ("import numpy\nimage_pixel_tensor = numpy.any(pixels, keepdims=True)", "ARR001", "image_pixel_tensor", "E1"),
        ("import torch\nimage_pixel_array = torch.ones(3, 4).any(dim=0)", "ARR001", "image_pixel_array", "E1"),
        ("from sqlalchemy import select\nasset_source_record = session.execute(select(1)).all()", "NAM038", "asset_source_record", "E0"),
        ("import sqlalchemy as sa\nasset_name_match = sa.column('name') is None", "NAM009", "asset_name_match", "E0"),
        ("import numpy\nasset_name_match = 1 in numpy.ones(3)", "NAM009", "asset_name_match", "E0"),
        ("from sqlalchemy import column\ncolumn = int\nasset_name_match = column(1) == 1", "NAM009", "asset_name_match", "E0"),
        ("import torch\nimage_mask_array = torch.ones(3) > 0", "ARR001", "image_mask_array", "E1"),
        ("def get_asset_status(asset_row_version: int): return asset_row_version > 1", "NAM029", "get_asset_status", "E0"),
        ("async def is_asset_ready(): return 5", "NAM030", "is_asset_ready", "E0"),
        ("for i in import_members: pass", "NAM027", "i", "E0"),
        ("asset12_import_path: str", "NAM025", "asset12_import_path", "E0"),
        ("previous_current_count: int", "NAM043", "previous_current_count", "E0"),
        ("from sqlalchemy import create_engine\nasset_write_session = create_engine(url)", "SEM003", "asset_write_session", "E1"),
        ("import numpy as np\nimage_pixel_count = np.zeros((10,20,3)).size", "ARR002", "image_pixel_count", "E1"),
        ("import torch\nasset_image_array = torch.ones((2, 3)).transpose(0, 1)", "ARR001", "asset_image_array", "E1"),
        ("import zarr\nasset_image_tensor = zarr.open_array(path)[:]", "ARR001", "asset_image_tensor", "E1"),
        ("import numpy as np\nimage_output_tensor = np.moveaxis(np.zeros((2, 3, 4)), -1, 0)", "ARR001", "image_output_tensor", "E1"),
        ("import numpy as np\nimage_width_pixels = np.zeros((1,2)).dtype", "ARR002", "image_width_pixels", "E1"),
        ("import time\ncapture_delay_seconds = time.monotonic_ns() / 1000000", "UNT001", "capture_delay_seconds", "E1"),
        ("import os as system\nWORKER_KEY_NAME='BadKey'\nsystem.environ.pop(WORKER_KEY_NAME)", "NAM020", "BadKey", "E0"),
        ("from os import environ as env\ndel env['ASTROPHOTO_BAD__NAME']", "NAM020", "ASTROPHOTO_BAD__NAME", "E0"),
        ("class AssetQueryModel(BaseModel):\n    media_asset_id: int = Field(alias='badName')", "API001", "badName", "E0"),
        (
            "class AssetQueryModel(BaseModel):\n    media_asset_id: int = Field(alias='id')\n    media_file_id: int = Field(serialization_alias='id')",
            "API002",
            "id",
            "E0",
        ),
        ("register(route_path_template='/assets/{BadId}')", "API001", "BadId", "E0"),
        ("NodeParameterDescriptor.create_float_parameter('BadName')", "API001", "BadName", "E0"),
        ("NodeParameterDescriptor('badName', label, 1)", "API001", "badName", "E0"),
        (
            "class AssetQueryModel(BaseModel):\n    media_asset_ids: list[int] = []\n    selected_asset_ids: list[int] = Field(alias='media_asset_ids')",
            "API002",
            "media_asset_ids",
            "E0",
        ),
        (
            "from typing import Annotated\nclass AssetQueryModel(BaseModel):\n    media_asset_id: Annotated[int, Field(alias='badName')]",
            "API001",
            "badName",
            "E0",
        ),
        ("HostNodeDefinition(declared_input_ports=(NodeInputPort('astrophoto_frame'),))", "API003", "astrophoto_frame", "E0"),
        (
            "SOURCE_IMAGE_INPUT = NodeInputPort('image')\nHostNodeDefinition(declared_input_ports=(SOURCE_IMAGE_INPUT, SOURCE_IMAGE_INPUT))",
            "API002",
            "image",
            "E0",
        ),
        ("import os\nos.environ.update(INVALID='bad')", "NAM020", "INVALID", "E0"),
        ("type('Bad Name', (), {})", "API001", "Bad Name", "E0"),
        ("register(public_operation_name='call_tool')", "API003", "call_tool", "E0"),
        ("HostNodeDefinition(node_type_identifier='bad node')", "API001", "bad node", "E0"),
        ("class ApplicationErrorCode(StrEnum):\n    FAILED = 'not_upper'", "API001", "not_upper", "E0"),
        ("__all__ = ['valid_name', 'valid_name']", "API002", "valid_name", "E0"),
        ("__all__ = ['missing_name']", "API004", "missing_name", "E0"),
        ("class AssetImageReader:\n    __slots__ = ('BadName',)", "API004", "BadName", "E0"),
        ("class AssetImageReader:\n    def read_asset_image(self): setattr(self, 'badName', 42)", "API004", "badName", "E0"),
    ],
)
def test_static_rule_reports_declaration_evidence(python_source_text, expected_rule_code, expected_symbol_name, expected_evidence_level):
    source_rule_diagnostics = inspect_python_source("src/library/assets.py", ast.parse(python_source_text))
    assert any(
        reported_rule_diagnostic.rule == expected_rule_code
        and reported_rule_diagnostic.symbol.split(".")[-1] == expected_symbol_name
        and reported_rule_diagnostic.evidence == expected_evidence_level
        for reported_rule_diagnostic in source_rule_diagnostics
    ), source_rule_diagnostics


@pytest.mark.parametrize(
    "python_source_text",
    [
        "class AssetQueryRecord:\n    __tablename__ = 'a" + "b" * 62 + "'",
        "class AssetQueryRecord:\n    __tablename__ = 'assets'\n    __table_args__ = (Index('ux_assets_name', 'name', unique=True),)",
        "from typing import Annotated\nAssetDisplayField = Annotated[str, field]\nasset_file_name: AssetDisplayField",
        "from typing import Annotated\nASSET_DISPLAY_SPEC = Annotated[str, field]",
        "from typing import NewType\nAssetImageId = NewType('AssetImageId', int)",
        "from dataclasses import dataclass\n@dataclass\nclass AssetImportSnapshot:\n    media_asset_id: int",
        "from typing import NamedTuple\nclass AssetImportRecord(NamedTuple):\n    media_asset_id: int",
        "class AssetQueryModel(BaseModel):\n    media_asset_id: int = Field(validation_alias='id', serialization_alias='asset_id')",
        "from math import isfinite\ndef is_sample_valid(sample_pixel_values): return all(isfinite(x) for x in sample_pixel_values)",
        "def request_operation_cancel(): return True",
        "def get_asset_status():\n    def is_asset_ready(): return True\n    return read_status()",
        "def get_asset_status(): return persist_change()",
        "def load_asset_image():\n    for i in range(5): pass",
        "from sqlalchemy.orm import Session\nasset_transaction_session = Session()",
        "from sqlalchemy import column as create_table_column\nasset_name_predicate = create_table_column('name') == 'M31'",
        "from sqlalchemy import select\nasset_reference_predicate = select(asset_id_column).where(filter_clause).exists()",
        "from sqlalchemy import select\nasset_source_records = session.execute(select(1).where(condition)).all()",
        "import sqlalchemy as database_query_builder\n"
        "asset_source_ids = session.scalars(database_query_builder.select(source_id).order_by(source_id)).all()",
        "from sqlalchemy.orm import Session\ndef read_asset_sources(database_read_session: Session):\n"
        "    asset_source_records = database_read_session.execute(query).mappings().all()",
        "from sqlalchemy import select\nasset_query_result = session.execute(select(1))\nasset_file_ids = asset_query_result.scalars().all()",
        "from sqlalchemy.engine import Result\nasset_query_result: Result[int]\nasset_source_records = asset_query_result.all()",
        "import sqlalchemy as database_query_builder\nasset_reference_predicate = database_query_builder.select(1).exists()",
        "from sqlalchemy import exists as build_exists_predicate\nasset_reference_predicate = build_exists_predicate()",
        "from sqlalchemy import exists\nasset_reference_predicate = exists()",
        "from sqlalchemy import select as select_asset_rows\nasset_lookup_query = select_asset_rows(1)\n"
        "asset_reference_predicate = asset_lookup_query.where(filter_clause).exists()",
        "from sqlalchemy import ColumnElement\ndef get_asset_filter(asset_id_column: ColumnElement[int]): return asset_id_column > 0",
        "from sqlalchemy.orm import Mapped\nclass AssetQueryRecord:\n    __tablename__ = 'assets'\n    media_asset_id: Mapped[int]\n"
        "asset_id_predicate = AssetQueryRecord.media_asset_id == 42",
        "import numpy\nimage_mask_array = numpy.ones(3) > 0",
        "import numpy\nmissing_pixel_mask = numpy.isnan(strip_rgb_pixels).any(axis=0)",
        "import numpy\nvalid_pixel_array = numpy.isfinite(numpy.ones((3, 2, 4))).all(axis=-1)",
        "import numpy as image_array_library\nimage_pixel_mask = image_array_library.any(image_pixels, 0)",
        "from numpy import isnan\nmissing_sample_mask = isnan(image_pixels)\nmissing_pixel_mask = missing_sample_mask.any(0)",
        "import numpy\nimage_pixel_mask = numpy.ones((2, 3, 4)).all(axis=(0, 2))",
        "import numpy\nimage_pixel_mask = numpy.ones(3).reshape((3, 1)).all(0)",
        "import numpy\nimage_pixel_mask = numpy.array([1, 2], ndmin=2).all(0)",
        "import numpy\nimage_pixel_mask = numpy.ones((*image_pixel_shape, 3)).all(0)",
        "import numpy\nimage_pixel_mask = numpy.ones(2).reshape(1, -1).all(0)",
        "import numpy\nimage_pixel_mask = numpy.ones((3, 2, 4)).all(axis=reduction_axes)",
        "import numpy\nimage_pixel_mask = numpy.ones(2).any(None, None, True)",
        "import numpy\nimage_pixel_array = numpy.all(image_pixels, out=numpy.empty(()))",
        "import numpy\ndef read_pixel_mask(source_image_array: numpy.ndarray):\n    missing_pixel_mask = source_image_array.any(axis=0)",
        "import numpy\nhas_missing_pixels = numpy.isnan(image_pixels).any()",
        "import torch\nimage_pixel_tensor = torch.any(image_pixels, dim=1)",
        "import torch\nimage_pixel_tensor = torch.ones(3, 4).all(dim=0)",
        "import torch\nimage_mask_tensor = torch.ones(3) > 0",
        "import torch\nasset_image_array = torch.ones((2, 3)).numpy()",
        "import os\nos.environ.get('PATH')",
        "import os\nos.environ.update(DBUS_SESSION_BUS_ADDRESS='disabled:')",
        "import os as system_environment_api\nsystem_environment_api = replacement\nsystem_environment_api.environ.pop('BadKey')",
        "class AssetQueryModel(BaseModel):\n    media_asset_id: int = Field(alias='id')",
        "register(route_path_template='/assets/{id}')",
        "NodeParameterDescriptor.create_float_parameter('exposure_seconds')",
        "class AssetQueryModel(BaseModel):\n    media_asset_id: int = Field(validation_alias='id')\n    media_file_id: int = Field(serialization_alias='id')",
        "from typing import ClassVar\nclass AssetQueryModel(BaseModel):\n    media_asset_id: ClassVar[int] = 3\n    media_file_id: int = Field(alias='media_asset_id')",
        "getattr(external, 'fixedHostName')",
        "def read_asset_image(): pass\n__all__ = ['read_asset_image']",
    ],
)
def test_valid_declaration_preserves_business_semantics(python_source_text):
    assert not inspect_python_source("src/library/assets.py", ast.parse(python_source_text))


def test_database_filter_preserves_invalid_source_errors(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(check_standards, "ROOT", tmp_path)
    (tmp_path / "asset_records.py").write_text("class AssetQueryModel:\n    __tablename__ = 'assets'", encoding="utf8")
    (tmp_path / "invalid_source.py").write_text("class ?", encoding="utf8")
    assert check_standards.main(["--path", ".", "--rule", "DBN001", "--format", "json"]) == 1
    diagnostic_json_report = json.loads(capsys.readouterr().out)
    assert [(source_rule_error["rule"], source_rule_error["line"]) for source_rule_error in diagnostic_json_report["errors"]] == [
        ("DBN001", 1),
        ("ENG001", 1),
    ]
    with pytest.raises(SystemExit) as invalid_rule_error:
        check_standards.main(["--path", ".", "--rule", "DBN999"])
    assert invalid_rule_error.value.code == 2
