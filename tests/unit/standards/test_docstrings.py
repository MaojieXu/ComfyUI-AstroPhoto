"""Tests for syntax-only English Google docstring checks."""

from __future__ import annotations

import ast

import pytest
from scripts.standards.diagnostics import Diagnostic
from scripts.standards.docstrings import check_docstrings


def check_sample_docstrings(module_relative_path: str, fixture_python_source: str) -> list[Diagnostic]:
    """Parse one fixture source and return checker diagnostics."""
    return check_docstrings(module_relative_path, ast.parse(fixture_python_source))


def collect_diagnostic_codes(module_relative_path: str, fixture_python_source: str) -> list[str]:
    """Return diagnostic rule IDs in report order."""
    return [
        reported_diagnostic_record.rule
        for reported_diagnostic_record in check_sample_docstrings(module_relative_path, fixture_python_source)
    ]


def collect_diagnostic_locations(module_relative_path: str, fixture_python_source: str) -> list[tuple[str, int, str]]:
    """Return each diagnostic rule, source line, and symbol."""
    return [
        (reported_diagnostic_record.rule, reported_diagnostic_record.line, reported_diagnostic_record.symbol)
        for reported_diagnostic_record in check_sample_docstrings(module_relative_path, fixture_python_source)
    ]


@pytest.mark.parametrize(
    ("module_relative_path", "fixture_python_source", "expected_rule_results"),
    [
        ("src/astrophoto/core/empty.py", '"""Module summary."""\n', []),
        (
            "src/astrophoto/core/value.py",
            '"""Module summary."""\n\nclass Value:\n    """Store one value."""\n\n    def read(self):\n        """Return the stored value."""\n        return self._value\n',
            [],
        ),
        (
            "tests/unit/test_values.py",
            '"""Test values."""\n\ndef test_reads_value():\n    assert make_value() == 1\n',
            [],
        ),
        (
            "src/astrophoto/core/callbacks.py",
            '"""Provide callbacks."""\n\ncallback = lambda value: value\n',
            [],
        ),
        (
            "src/astrophoto/core/properties.py",
            '"""Provide properties."""\n\n'
            "class Item:\n"
            '    """Store an item."""\n\n'
            "    @property\n"
            "    def name(self):\n"
            "        return self._name\n\n"
            "    @property\n"
            "    def label(self):\n"
            '        return f"item:{self._name}"\n\n'
            "    @property\n"
            "    def present(self):\n"
            "        return self._name is not None\n",
            [],
        ),
    ],
)
def test_clean_docstrings_and_explicit_exceptions(
    module_relative_path: str,
    fixture_python_source: str,
    expected_rule_results: list[str],
) -> None:
    assert [
        reported_diagnostic_record.message
        for reported_diagnostic_record in check_sample_docstrings(module_relative_path, fixture_python_source)
    ] == expected_rule_results


@pytest.mark.parametrize(
    ("module_relative_path", "fixture_python_source", "expected_diagnostic_record"),
    [
        (
            "src/astrophoto/core/empty.py",
            "VALUE = 1\n",
            ("DOC001", 1, "<module>"),
        ),
        (
            "src/astrophoto/core/empty.py",
            '"""\n"""\n',
            ("DOC001", 1, "<module>"),
        ),
        (
            "src/astrophoto/core/classes.py",
            '"""Module summary."""\n\nclass Value:\n    VALUE = 1\n',
            ("DOC001", 3, "Value"),
        ),
        (
            "src/astrophoto/core/functions.py",
            '"""Module summary."""\n\ndef load():\n    return 1\n',
            ("DOC001", 3, "load"),
        ),
        (
            "src/astrophoto/core/functions.py",
            '"""Module summary."""\n\nasync def load():\n    return 1\n',
            ("DOC001", 3, "load"),
        ),
        (
            "src/astrophoto/core/classes.py",
            '"""Module summary."""\n\nclass Value:\n    """Store a value."""\n\n    def read(self):\n        return 1\n',
            ("DOC001", 6, "Value.read"),
        ),
    ],
)
def test_summary_rules_report_missing_module_class_and_function_docstrings(
    module_relative_path: str,
    fixture_python_source: str,
    expected_diagnostic_record: tuple[str, int, str],
) -> None:
    assert collect_diagnostic_locations(module_relative_path, fixture_python_source) == [expected_diagnostic_record]


def test_documented_cases_require_valid_sections() -> None:
    fixture_python_source = r'''"""Test values."""

def helper(value):
    return value

def test_chinese_doc():
    """\u4e2d\u6587\u6458\u8981\u3002"""
    assert helper(1) == 1
'''

    assert collect_diagnostic_locations("tests/unit/test_values.py", fixture_python_source) == [
        ("DOC001", 3, "helper"),
        ("DOC008", 7, "test_chinese_doc"),
    ]


@pytest.mark.parametrize(
    ("module_relative_path", "fixture_python_source"),
    [
        ("tests/unit/test_values.py", '"""Test values."""\n\ndef test_value():\n    pass\n'),
        ("src/astrophoto_software/siril/tests/test_adapter.py", '"""Test adapter."""\n\nasync def test_value():\n    pass\n'),
        ("src/test_layout.py", '"""Test layout."""\n\ndef test_value():\n    pass\n'),
    ],
)
def test_named_test_cases_may_omit_docstrings(module_relative_path: str, fixture_python_source: str) -> None:
    assert check_sample_docstrings(module_relative_path, fixture_python_source) == []


def test_non_test_named_function_in_test_file_still_needs_summary() -> None:
    fixture_python_source = '"""Test values."""\n\ndef exercise_value():\n    pass\n'

    assert collect_diagnostic_locations("tests/unit/test_values.py", fixture_python_source) == [
        ("DOC001", 3, "exercise_value"),
    ]


def test_nontrivial_property_and_computed_value_need_docstrings() -> None:
    fixture_python_source = (
        '"""Provide properties."""\n\n'
        "class Item:\n"
        '    """Store an item."""\n\n'
        "    @property\n"
        "    def computed(self):\n"
        "        return load_value(self._name)\n\n"
        "    @property\n"
        "    def complex(self):\n"
        "        value = self._name.strip()\n"
        "        return value.lower()\n"
    )

    assert collect_diagnostic_locations("src/astrophoto/core/properties.py", fixture_python_source) == [
        ("DOC001", 7, "Item.computed"),
        ("DOC001", 11, "Item.complex"),
    ]


@pytest.mark.parametrize(
    ("fixture_python_source", "expected_rule_results"),
    [
        (
            '"""Module summary."""\n\n'
            "def render(value, count):\n"
            '    """Render a value.\n\n'
            "    Args:\n"
            "        value: Value to render.\n"
            "        count: Number of copies to render.\n"
            "        value: Duplicate entry.\n"
            '    """\n'
            "    first = format_value(value)\n"
            "    return first * count\n",
            [("DOC004", 9, "render")],
        ),
        (
            '"""Module summary."""\n\n'
            "def transfer(source, destination):\n"
            '    """Transfer one file.\n\n'
            "    Args:\n"
            "        source: Existing file.\n"
            "        stale: Unknown parameter.\n"
            '    """\n'
            "    data = read_file(source)\n"
            "    write_file(destination, data)\n",
            [("DOC003", 6, "transfer")],
        ),
        (
            '"""Module summary."""\n\n'
            "def transfer(source, destination):\n"
            '    """Transfer one file.\n\n'
            "    Args:\n"
            "        source: Existing file.\n"
            "        destination:\n"
            '    """\n'
            "    data = read_file(source)\n"
            "    write_file(destination, data)\n",
            [("DOC002", 8, "transfer")],
        ),
        (
            '"""Module summary."""\n\n'
            "def transfer(source, destination):\n"
            '    """Transfer one file."""\n'
            "    data = read_file(source)\n"
            "    write_file(destination, data)\n",
            [("DOC002", 3, "transfer")],
        ),
    ],
)
def test_args_rule_detects_duplicates_unknown_and_missing_parameters(
    fixture_python_source: str,
    expected_rule_results: list[tuple[str, int, str]],
) -> None:
    assert collect_diagnostic_locations("src/astrophoto/core/io.py", fixture_python_source) == expected_rule_results


def test_simple_functions_may_omit_args_but_partial_args_sections_are_checked() -> None:
    fixture_python_source = (
        '"""Module summary."""\n\n'
        "def scale(value, factor):\n"
        '    """Scale one value."""\n'
        "    return value * factor\n\n"
        "def add(value, amount):\n"
        '    """Add two values.\n\n'
        "    Args:\n"
        "        value: Base value.\n"
        '    """\n'
        "    return value + amount\n"
    )

    assert collect_diagnostic_locations("src/astrophoto/core/math.py", fixture_python_source) == [
        ("DOC003", 10, "add"),
    ]


def test_args_match_positional_variadic_keyword_only_and_bound_parameters() -> None:
    fixture_python_source = (
        '"""Module summary."""\n\n'
        "class Writer:\n"
        '    """Write values."""\n\n'
        "    def write(self, source, /, *items, mode, **options):\n"
        '        """Write a batch.\n\n'
        "        Args:\n"
        "            source: Input source.\n"
        "            *items: Extra items to write.\n"
        "            mode: Output mode.\n"
        "            **options: Backend options.\n"
        '        """\n'
        "        output = open_output(source, mode)\n"
        "        output.write_all(items, options)\n"
        "        return output\n\n"
        "    @classmethod\n"
        "    def create(cls, target):\n"
        '        """Create one writer.\n\n'
        "        Args:\n"
        "            target: Destination target.\n"
        '        """\n'
        "        writer = cls()\n"
        "        writer.attach(target)\n"
        "        return writer\n"
    )

    assert check_sample_docstrings("src/astrophoto/core/writer.py", fixture_python_source) == []


@pytest.mark.parametrize(
    ("fixture_python_source", "expected_rule_results"),
    [
        (
            '"""Module summary."""\n\n'
            "def values():\n"
            '    """Produce values.\n\n'
            "    Returns:\n"
            "        Each stored value.\n"
            '    """\n'
            "    yield 1\n",
            [("DOC006", 6, "values")],
        ),
        (
            '"""Module summary."""\n\n'
            "def value():\n"
            '    """Return one value.\n\n'
            "    Yields:\n"
            "        The stored value.\n"
            '    """\n'
            "    return 1\n",
            [("DOC005", 6, "value")],
        ),
        (
            '"""Module summary."""\n\n'
            "def values():\n"
            '    """Produce values.\n\n'
            "    Returns:\n"
            "        A final value.\n\n"
            "    Yields:\n"
            "        Each stored value.\n"
            '    """\n'
            "    yield 1\n",
            [("DOC006", 6, "values")],
        ),
        (
            '"""Module summary."""\n\n'
            "async def values():\n"
            '    """Produce values.\n\n'
            "    Yields:\n"
            "        Each stored value.\n"
            '    """\n'
            "    yield 1\n",
            [],
        ),
        (
            '"""Module summary."""\n\n'
            "def value() -> None:\n"
            '    """Finish without returning data.\n\n'
            "    Returns:\n"
            "        No value.\n"
            '    """\n'
            "    pass\n",
            [("DOC005", 6, "value")],
        ),
        (
            '"""Module summary."""\n\n'
            "def value():\n"
            '    """Finish without returning data.\n\n'
            "    Returns:\n"
            "        No value.\n"
            '    """\n'
            "    result = compute()\n"
            "    print(result)\n",
            [("DOC005", 6, "value")],
        ),
    ],
)
def test_returns_and_yields_follow_callable_generator_behavior(
    fixture_python_source: str,
    expected_rule_results: list[tuple[str, int, str]],
) -> None:
    assert collect_diagnostic_locations("src/astrophoto/core/values.py", fixture_python_source) == expected_rule_results


def test_nested_yield_preserves_outer_return() -> None:
    fixture_python_source = (
        '"""Module summary."""\n\n'
        "def outer():\n"
        '    """Return the created iterator.\n\n'
        "    Returns:\n"
        "        An iterator factory.\n"
        '    """\n'
        "    def inner():\n"
        '        """Yield one value."""\n'
        "        yield 1\n"
        "    return inner\n"
    )

    assert check_sample_docstrings("src/astrophoto/core/values.py", fixture_python_source) == []


@pytest.mark.parametrize(
    ("fixture_python_source", "expected_rule_lines"),
    [
        (
            '"""Module summary"""\n',
            [(1, "DOC007", "<module>")],
        ),
        (
            '"""Module summary.\nMore detail on the same block."""\n',
            [(2, "DOC007", "<module>")],
        ),
        (
            '"""\n.\n"""\n',
            [(2, "DOC007", "<module>")],
        ),
        (
            '"""Module summary.\n\nargs:\n    value: Stored value.\n"""\n',
            [(3, "DOC007", "<module>")],
        ),
        (
            '"""Module summary.\n\nArgs: value\n"""\n',
            [(3, "DOC007", "<module>")],
        ),
        (
            '"""Module summary.\n\n  Args:\n        value: Stored value.\n"""\n',
            [(4, "DOC007", "<module>")],
        ),
        (
            '"""Module summary.\n\nArgs:\n\n    value: Stored value.\n"""\n',
            [(3, "DOC007", "<module>")],
        ),
        (
            '"""Module summary.\n\nReturns:\n    The value.\nYields:\n    Another value.\n"""\n',
            [(5, "DOC007", "<module>")],
        ),
        (
            '"""Module summary.\n\nArgs:\n    value: Stored value.\n\nArgs:\n    value: Stored value.\n"""\n',
            [(6, "DOC007", "<module>")],
        ),
    ],
)
def test_google_format_rule_reports_structure_prose_and_heading_errors(
    fixture_python_source: str,
    expected_rule_lines: list[tuple[int, str, str]],
) -> None:
    assert collect_diagnostic_locations("src/astrophoto/core/formatting.py", fixture_python_source) == [
        (expected_rule_code, expected_line_number, expected_symbol_name)
        for expected_line_number, expected_rule_code, expected_symbol_name in expected_rule_lines
    ]


@pytest.mark.parametrize(
    ("docstring_entry_text", "expected_rule_results"),
    [
        ("value = 1", ("DOC007", 7, "read")),
        ("  value: Six-space entry.", ("DOC007", 7, "read")),
        ("        value: Twelve-space entry.", ("DOC007", 7, "read")),
    ],
)
def test_structured_section_entries_use_google_indentation(
    docstring_entry_text: str,
    expected_rule_results: tuple[str, int, str],
) -> None:
    fixture_python_source = (
        '"""Module summary."""\n\n'
        "def read(value):\n"
        '    """Read one value.\n\n'
        "    Args:\n"
        f"        {docstring_entry_text}\n"
        '    """\n'
        "    first = normalize(value)\n"
        "    return first\n"
    )

    assert expected_rule_results in collect_diagnostic_locations("src/astrophoto/core/read.py", fixture_python_source)


def test_valid_full_google_docstrings_allow_continuations_and_sections() -> None:
    fixture_python_source = (
        '"""Module summary.\n\n'
        "This paragraph explains the module without a Google heading.\n"
        '"""\n\n'
        "class Loader:\n"
        '    """Load persisted values.\n\n'
        "    Attributes:\n"
        "        path: Existing file path used for reads.\n"
        '    """\n\n'
        "    def load(self, path, locale='en'):\n"
        '        """Load one value from disk.\n\n'
        "        Args:\n"
        "            path: Existing file path. Missing files are rejected before\n"
        "                any state changes occur.\n"
        "            locale: Locale identifier for validation messages.\n\n"
        "        Returns:\n"
        "            The decoded value from the file.\n\n"
        "        Raises:\n"
        "            OSError: If the file cannot be read.\n"
        '        """\n'
        "        data = read_path(path, locale)\n"
        "        return decode(data)\n"
    )

    assert check_sample_docstrings("src/astrophoto/core/loader.py", fixture_python_source) == []


def test_args_syntax_error_is_reported_as_format_without_set_cascade() -> None:
    fixture_python_source = (
        '"""Module summary."""\n\n'
        "def read(value):\n"
        '    """Read one value.\n\n'
        "    Args:\n"
        "        value = stored value\n"
        '    """\n'
        "    decoded = decode(value)\n"
        "    return decoded\n"
    )

    assert collect_diagnostic_locations("src/astrophoto/core/read.py", fixture_python_source) == [
        ("DOC007", 7, "read"),
    ]


def test_language_rule_catches_non_english_prose_and_allows_scientific_symbols() -> None:
    fixture_python_source = r'''"""Module summary."""

def translate():
    """\u4e2d\u6587\u6458\u8981\u3002"""
    return 1

def wavelength(value):
    """Convert a wavelength in \u03bb and \u00b5m units."""
    return value
'''

    reported_rule_findings = check_sample_docstrings("src/astrophoto/core/language.py", fixture_python_source)

    assert [
        (reported_diagnostic_record.rule, reported_diagnostic_record.line, reported_diagnostic_record.symbol)
        for reported_diagnostic_record in reported_rule_findings
    ] == [
        ("DOC008", 4, "translate"),
    ]


def test_repeated_checks_return_sorted_diagnostics() -> None:
    fixture_python_source = '"""Module summary"""\n\ndef bad():\n    pass\n'

    first_validation_results = check_docstrings("src/astrophoto/core/bad.py", ast.parse(fixture_python_source))
    second_validation_results = check_docstrings("src/astrophoto/core/bad.py", ast.parse(fixture_python_source))

    assert first_validation_results == second_validation_results
    assert [
        (reported_diagnostic_record.line, reported_diagnostic_record.rule) for reported_diagnostic_record in first_validation_results
    ] == [
        (1, "DOC007"),
        (3, "DOC001"),
    ]
    assert all(isinstance(reported_diagnostic_record, Diagnostic) for reported_diagnostic_record in first_validation_results)
    assert all(reported_diagnostic_record.path == "src/astrophoto/core/bad.py" for reported_diagnostic_record in first_validation_results)


def test_nested_definitions_use_qualified_symbols() -> None:
    fixture_python_source = (
        '"""Module summary."""\n\n'
        "class Outer:\n"
        '    """Hold nested definitions."""\n\n'
        "    def method(self):\n"
        '        """Run nested work."""\n'
        "        def inner():\n"
        "            return 1\n"
        "        return inner()\n"
    )

    assert collect_diagnostic_locations("src/astrophoto/core/nested.py", fixture_python_source) == [
        ("DOC001", 8, "Outer.method.inner"),
    ]


def test_missing_summary_on_exempt_test_with_present_docstring_is_format_error() -> None:
    fixture_python_source = '"""Test values."""\n\ndef test_value():\n    """Args:\n    """\n'

    assert collect_diagnostic_locations("tests/unit/test_values.py", fixture_python_source) == [
        ("DOC007", 3, "test_value"),
    ]
