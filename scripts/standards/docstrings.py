"""Check English Google-style docstrings with stable DOC diagnostics.

The checks stay syntax-only so they can run without importing project code.
Rules are DOC001 for missing summaries, DOC002 for missing parameter
descriptions, DOC003 for parameter-name mismatches, DOC004 for duplicate Args
entries, DOC005 for return-value section conflicts, DOC006 for generator
Returns sections, DOC007 for Google formatting, and DOC008 for non-English
prose. DOC009, DOC010 and DOC015 assess the information in otherwise valid prose.
"""

from __future__ import annotations

import ast
import inspect
import re
from dataclasses import dataclass

from .diagnostics import Diagnostic

_DocumentedNode = ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef

_SECTION_HEADINGS: dict[str, tuple[str, bool]] = {
    "args": ("Args", True),
    "argument": ("Args", False),
    "arguments": ("Args", False),
    "keyword args": ("Args", False),
    "returns": ("Returns", True),
    "return": ("Returns", False),
    "yields": ("Yields", True),
    "yield": ("Yields", False),
    "raises": ("Raises", True),
    "raise": ("Raises", False),
    "attributes": ("Attributes", True),
    "example": ("Example", True),
    "examples": ("Examples", True),
    "note": ("Note", True),
    "notes": ("Notes", True),
    "references": ("References", True),
    "see also": ("See Also", True),
    "todo": ("Todo", True),
    "warning": ("Warning", True),
    "warnings": ("Warnings", True),
}
_STRUCTURED_SECTIONS = frozenset({"Args", "Attributes", "Raises"})
_INLINE_STRUCTURED_SECTIONS = frozenset({"Args", "Returns", "Yields", "Raises", "Attributes"})
_SENTENCE_ENDINGS = (".", "!", "?")
_PARAMETER_HEAD = re.compile(r"(?P<stars>\*{0,2})(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?:\s*\((?P<annotation>.+)\))?")
_EXCEPTION_HEAD = re.compile(r"(?:[A-Za-z_][A-Za-z0-9_]*\.)*[A-Za-z_][A-Za-z0-9_]*")
_NON_ENGLISH_TEXT = re.compile(
    r"[\u0400-\u052f\u0530-\u058f\u0590-\u05ff\u0600-\u06ff"
    r"\u0700-\u074f\u0750-\u077f\u0780-\u07ff\u08a0-\u08ff"
    r"\u0900-\u0dff\u0e00-\u0fff\u1000-\u109f\u10a0-\u10ff"
    r"\u1100-\u11ff\u1200-\u137f\u13a0-\u13ff\u1780-\u18af"
    r"\u3040-\u30ff\u3100-\u312f\u3130-\u318f\u3400-\u4dbf"
    r"\u4e00-\u9fff\ua000-\ua4cf\uac00-\ud7af\uf900-\ufaff]"
)


@dataclass(frozen=True, slots=True)
class _DocLine:
    """Pair one cleaned docstring line with its source line number."""

    number: int
    text: str


@dataclass(frozen=True, slots=True)
class _Section:
    """Store one recognized Google section and its indented lines."""

    heading: str
    header: _DocLine
    content: tuple[_DocLine, ...]


@dataclass(frozen=True, slots=True)
class _Entry:
    """Store a documented warning or parameter entry."""

    name: str
    line: int
    described: bool
    description: str


@dataclass(frozen=True, slots=True)
class _SectionResult:
    """Capture parsed entries and whether a section's entries were well formed."""

    section: _Section
    entries: tuple[_Entry, ...]
    valid: bool


def _add(
    diagnostics: list[Diagnostic],
    path: str,
    line: int,
    rule: str,
    symbol: str,
    message: str,
) -> None:
    """Append one diagnostic that retains the supplied POSIX path."""
    diagnostics.append(Diagnostic(path, line, rule, symbol, message))


def _docstring_constant(node: _DocumentedNode) -> ast.Constant | None:
    """Return the first statement when it is a string docstring.

    Args:
        node: Module, class, or function definition to inspect.

    Returns:
        The leading string constant, or None when no docstring exists.
    """
    if not node.body:
        return None
    statement = node.body[0]
    if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant) and isinstance(statement.value.value, str):
        return statement.value
    return None


def _documentation_lines(node: _DocumentedNode) -> list[_DocLine]:
    """Return cleaned docstring lines mapped to source line numbers.

    Args:
        node: Module, class, or function whose leading docstring is inspected.

    Returns:
        Cleaned lines with source locations, or an empty list without a docstring.
    """
    constant = _docstring_constant(node)
    if constant is None:
        return []
    raw = constant.value
    cleaned = inspect.cleandoc(raw)
    if not cleaned:
        return []
    raw_lines = raw.splitlines()
    start_line = constant.lineno or 1
    lines: list[_DocLine] = []
    cursor = 0
    for text in cleaned.splitlines():
        target = text.strip()
        found = cursor
        while found < len(raw_lines):
            candidate = raw_lines[found].expandtabs(4).strip()
            if candidate == target or (not target and not candidate):
                break
            found += 1
        if found >= len(raw_lines):
            found = min(cursor, max(len(raw_lines) - 1, 0))
        lines.append(_DocLine(start_line + found, text))
        cursor = found + 1
    return lines


def _has_summary(lines: list[_DocLine]) -> bool:
    """Return whether the first cleaned line is a non-heading summary.

    Args:
        lines: Cleaned docstring lines.

    Returns:
        True when the first line contains a summary instead of a section heading.
    """
    if not lines or not lines[0].text.strip():
        return False
    head, separator, _ = lines[0].text.strip().partition(":")
    if separator and _normalise_heading(head) in _SECTION_HEADINGS:
        return False
    return True


def _normalise_heading(text: str) -> str:
    """Normalise a candidate Google heading for case-insensitive lookup."""
    return " ".join(text.strip().casefold().split())


def _heading_info(text: str) -> tuple[str, bool, int] | None:
    """Identify a Google heading, its surface form, and its indentation.

    Args:
        text: One cleaned docstring line.

    Returns:
        Canonical heading, spelling validity, and indentation width.
    """
    expanded = text.expandtabs(4)
    stripped = expanded.strip()
    if not stripped.endswith(":"):
        return None
    match = _SECTION_HEADINGS.get(_normalise_heading(stripped[:-1]))
    if match is None:
        return None
    canonical, spelling_ok = match
    indent = len(expanded) - len(expanded.lstrip(" "))
    valid_surface = spelling_ok and expanded.rstrip() == f"{canonical}:"
    return canonical, valid_surface, indent


def _indent_width(text: str) -> int:
    """Count leading spaces after expanding tabs to four columns.

    Args:
        text: One docstring line with original indentation.

    Returns:
        Leading indentation width in spaces.
    """
    expanded = text.expandtabs(4)
    return len(expanded) - len(expanded.lstrip(" "))


def _check_language(
    path: str,
    symbol: str,
    lines: list[_DocLine],
    diagnostics: list[Diagnostic],
) -> None:
    """Report the first line containing a non-English script.

    Args:
        path: Repository-relative POSIX path.
        symbol: Qualified Python symbol owning the docstring.
        lines: Cleaned docstring lines.
        diagnostics: Mutable result list.
    """
    for line in lines:
        if _NON_ENGLISH_TEXT.search(line.text):
            _add(
                diagnostics,
                path,
                line.number,
                "DOC008",
                symbol,
                "Write docstrings in English; found non-English text.",
            )
            return


def _check_summary_format(
    path: str,
    symbol: str,
    lines: list[_DocLine],
    diagnostics: list[Diagnostic],
) -> None:
    """Check one-line summary punctuation and blank-line separation.

    Args:
        path: Repository-relative POSIX path.
        symbol: Qualified Python symbol owning the docstring.
        lines: Cleaned docstring lines.
        diagnostics: Mutable result list.
    """
    if not lines:
        return
    summary = lines[0].text.strip()
    if not summary:
        return
    non_english = bool(_NON_ENGLISH_TEXT.search(summary))
    if not summary.endswith(_SENTENCE_ENDINGS):
        if not non_english:
            _add(
                diagnostics,
                path,
                lines[0].number,
                "DOC007",
                symbol,
                "End the summary with sentence punctuation.",
            )
    elif not summary.rstrip("".join(_SENTENCE_ENDINGS)).strip():
        _add(
            diagnostics,
            path,
            lines[0].number,
            "DOC007",
            symbol,
            "Write a meaningful one-line summary.",
        )
    if len(lines) > 1 and lines[1].text.strip():
        _add(
            diagnostics,
            path,
            lines[1].number,
            "DOC007",
            symbol,
            "Leave one blank line after the summary.",
        )


def _entry_parts(text: str) -> tuple[str, str] | None:
    """Split a section entry at its first top-level colon.

    Args:
        text: Stripped entry line.

    Returns:
        Entry head and description, or None when no top-level colon exists.
    """
    depth = 0
    for index, character in enumerate(text):
        if character == "(":
            depth += 1
        elif character == ")" and depth:
            depth -= 1
        elif character == ":" and depth == 0:
            head = text[:index].strip()
            if not head:
                return None
            return head, text[index + 1 :].strip()
    return None


def _parse_entry(text: str, heading: str) -> tuple[str, str] | None:
    """Validate one named section entry and return its name and description.

    Args:
        text: Stripped entry line.
        heading: Canonical Google section heading.

    Returns:
        Normalised entry name and inline description, or None when malformed.
    """
    parts = _entry_parts(text)
    if parts is None:
        return None
    head, description = parts
    if heading == "Raises":
        if _EXCEPTION_HEAD.fullmatch(head) is None:
            return None
        return head, description
    if heading != "Args" and head.startswith("*"):
        return None
    match = _PARAMETER_HEAD.fullmatch(head)
    if match is None:
        return None
    return match.group("name"), description


def _parse_section(
    path: str,
    symbol: str,
    section: _Section,
    diagnostics: list[Diagnostic],
) -> _SectionResult:
    """Validate one Google section and parse structured entries.

    Args:
        path: Repository-relative POSIX path.
        symbol: Qualified callable or class owning the docstring.
        section: Recognized section and its lines.
        diagnostics: Mutable result list.

    Returns:
        Parsed entries and syntax validity for the section.
    """
    nonblank = [line for line in section.content if line.text.strip()]
    if not nonblank:
        _add(
            diagnostics,
            path,
            section.header.number,
            "DOC007",
            symbol,
            f"Add indented content below {section.heading}:.",
        )
        return _SectionResult(section, (), False)
    if section.content and not section.content[0].text.strip():
        _add(
            diagnostics,
            path,
            section.header.number,
            "DOC007",
            symbol,
            f"Place {section.heading}: content directly below its heading.",
        )
    if section.heading not in _STRUCTURED_SECTIONS:
        for line in nonblank:
            if _indent_width(line.text) < 4:
                _add(
                    diagnostics,
                    path,
                    line.number,
                    "DOC007",
                    symbol,
                    f"Indent {section.heading}: content by four spaces.",
                )
                return _SectionResult(section, (), False)
        return _SectionResult(section, (), True)

    entries: list[_Entry] = []
    valid = True
    saw_entry = False
    bad_continuation = False
    current: tuple[_DocLine, str, str, list[str]] | None = None
    for line in section.content:
        stripped = line.text.strip()
        if not stripped:
            continue
        indent = _indent_width(line.text)
        if indent < 4:
            _add(
                diagnostics,
                path,
                line.number,
                "DOC007",
                symbol,
                f"Indent {section.heading}: entries by four spaces.",
            )
            valid = False
            current = None
            continue
        if indent > 4:
            if not saw_entry:
                if not bad_continuation:
                    _add(
                        diagnostics,
                        path,
                        line.number,
                        "DOC007",
                        symbol,
                        f"Start {section.heading}: entries at four spaces.",
                    )
                    bad_continuation = True
                valid = False
            elif current is not None:
                current[3].append(stripped)
            continue
        if current is not None:
            entries.append(
                _Entry(
                    current[1],
                    current[0].number,
                    bool(current[2] or any(part.strip() for part in current[3])),
                    " ".join([current[2], *current[3]]).strip(),
                )
            )
            current = None
        parsed = _parse_entry(stripped, section.heading)
        if parsed is None:
            _add(
                diagnostics,
                path,
                line.number,
                "DOC007",
                symbol,
                f"Format {section.heading}: entries as 'name: description'.",
            )
            valid = False
            saw_entry = True
            continue
        name, description = parsed
        current = (line, name, description, [])
        saw_entry = True
    if current is not None:
        entries.append(
            _Entry(
                current[1],
                current[0].number,
                bool(current[2] or any(part.strip() for part in current[3])),
                " ".join([current[2], *current[3]]).strip(),
            )
        )
    if section.heading != "Args":
        for entry in entries:
            if not entry.described:
                _add(
                    diagnostics,
                    path,
                    entry.line,
                    "DOC007",
                    symbol,
                    f"Describe each {section.heading}: entry.",
                )
                valid = False
    return _SectionResult(section, tuple(entries), valid)


def _collect_sections(
    path: str,
    symbol: str,
    lines: list[_DocLine],
    diagnostics: list[Diagnostic],
) -> list[_SectionResult]:
    """Find and validate Google sections in a cleaned docstring.

    Args:
        path: Repository-relative POSIX path.
        symbol: Qualified Python symbol owning the docstring.
        lines: Cleaned docstring lines beginning with the summary.
        diagnostics: Mutable result list.

    Returns:
        Parsed section results in source order.
    """
    results: list[_SectionResult] = []
    seen: set[str] = set()
    index = 0
    while index < len(lines):
        line = lines[index]
        expanded = line.text.expandtabs(4)
        if not expanded.strip():
            index += 1
            continue
        info = _heading_info(expanded)
        if info is not None:
            canonical, valid_surface, indent = info
            if indent:
                if indent < 4 and index:
                    _add(
                        diagnostics,
                        path,
                        line.number,
                        "DOC007",
                        symbol,
                        f"Place the {canonical}: heading at the docstring margin.",
                    )
                index += 1
                continue
            if index == 0:
                index += 1
                continue
            if not valid_surface:
                _add(
                    diagnostics,
                    path,
                    line.number,
                    "DOC007",
                    symbol,
                    f"Use the Google section heading '{canonical}:'.",
                )
            if index > 1 and lines[index - 1].text.strip():
                _add(
                    diagnostics,
                    path,
                    line.number,
                    "DOC007",
                    symbol,
                    "Separate Google sections with a blank line.",
                )
            end = index + 1
            while end < len(lines):
                next_text = lines[end].text.expandtabs(4)
                if next_text.strip() and not next_text.startswith(" "):
                    break
                end += 1
            if canonical in seen:
                _add(
                    diagnostics,
                    path,
                    line.number,
                    "DOC007",
                    symbol,
                    f"Use the {canonical}: section at most once.",
                )
            else:
                seen.add(canonical)
            section = _Section(canonical, line, tuple(lines[index + 1 : end]))
            results.append(_parse_section(path, symbol, section, diagnostics))
            index = end
            continue
        if index and not expanded.startswith(" "):
            head, separator, tail = expanded.partition(":")
            if separator and tail.strip():
                info = _SECTION_HEADINGS.get(_normalise_heading(head))
                if info is not None and info[0] in _INLINE_STRUCTURED_SECTIONS:
                    _add(
                        diagnostics,
                        path,
                        line.number,
                        "DOC007",
                        symbol,
                        f"Place {info[0]}: content on indented lines below its heading.",
                    )
        index += 1
    return results


def _decorator_names(node: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    """Return simple decorator names, including attributes and call wrappers.

    Args:
        node: Function or method with decorators to inspect.

    Returns:
        Final names of direct name, attribute, and called decorators.
    """
    names: set[str] = set()
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        if isinstance(target, ast.Name):
            names.add(target.id)
        elif isinstance(target, ast.Attribute):
            names.add(target.attr)
    return names


def _function_statements(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.stmt]:
    """Return function statements with a leading docstring removed.

    Args:
        node: Function or method definition.

    Returns:
        Body statements after any leading docstring expression.
    """
    statements = list(node.body)
    if (
        statements
        and isinstance(statements[0], ast.Expr)
        and isinstance(statements[0].value, ast.Constant)
        and isinstance(statements[0].value.value, str)
    ):
        return statements[1:]
    return statements


def _is_simple_function(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Recognize a one-statement callable that can keep a summary-only docstring.

    Args:
        node: Function or method definition.

    Returns:
        True for a single simple statement outside the docstring.
    """
    statements = _function_statements(node)
    if len(statements) != 1:
        return False
    return isinstance(
        statements[0],
        (
            ast.Return,
            ast.Assign,
            ast.AnnAssign,
            ast.AugAssign,
            ast.Expr,
            ast.Raise,
            ast.Pass,
            ast.Delete,
        ),
    )


def _is_simple_value(node: ast.expr) -> bool:
    """Recognize side-effect-free property expressions that need no docstring.

    Args:
        node: Expression returned by a candidate property.

    Returns:
        True when the expression contains no calls, comprehensions, or nested scopes.
    """
    excluded = (
        ast.Call,
        ast.Await,
        ast.Yield,
        ast.YieldFrom,
        ast.Lambda,
        ast.NamedExpr,
        ast.ListComp,
        ast.SetComp,
        ast.DictComp,
        ast.GeneratorExp,
    )
    return not any(isinstance(child, excluded) for child in ast.walk(node))


def _is_simple_property(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Recognize a read-only property that returns a stored value directly.

    Args:
        node: Function or method definition.

    Returns:
        True for a direct property getter or cached-property getter.
    """
    decorators = _decorator_names(node)
    if not decorators.intersection({"property", "cached_property", "getter"}):
        return False
    statements = _function_statements(node)
    return (
        len(statements) == 1
        and isinstance(statements[0], ast.Return)
        and statements[0].value is not None
        and _is_simple_value(statements[0].value)
    )


def _signature_parameters(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    bound_method: bool,
) -> list[str]:
    """Return documented parameter names in declaration order.

    Args:
        node: Function or method definition.
        bound_method: Whether the definition belongs directly to a class scope.

    Returns:
        Parameter names without bound self or cls values and without stars.
    """
    arguments = node.args
    positional = [*arguments.posonlyargs, *arguments.args]
    if bound_method and positional:
        decorators = _decorator_names(node)
        if "classmethod" in decorators:
            positional = positional[1:]
        elif "staticmethod" not in decorators and positional[0].arg in {"self", "cls"}:
            positional = positional[1:]
    names = [argument.arg for argument in positional]
    if arguments.vararg is not None:
        names.append(arguments.vararg.arg)
    names.extend(argument.arg for argument in arguments.kwonlyargs)
    if arguments.kwarg is not None:
        names.append(arguments.kwarg.arg)
    return names


def _requires_args_section(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    expected: list[str],
) -> bool:
    """Require Args only when a multi-statement callable has named parameters."""
    return bool(expected) and not _is_simple_function(node)


def _check_args_entries(
    path: str,
    symbol: str,
    expected: list[str],
    result: _SectionResult,
    diagnostics: list[Diagnostic],
) -> None:
    """Check duplicates, unknown or missing parameters, and empty descriptions.

    Args:
        path: Repository-relative POSIX path.
        symbol: Qualified callable owning the Args section.
        expected: Signature parameter names.
        result: Parsed Args section.
        diagnostics: Mutable result list.
    """
    entries = result.entries
    seen: set[str] = set()
    duplicates: set[str] = set()
    for entry in entries:
        if entry.name in seen:
            if entry.name not in duplicates:
                _add(
                    diagnostics,
                    path,
                    entry.line,
                    "DOC004",
                    symbol,
                    f"Duplicate Args: entry for parameter '{entry.name}'.",
                )
                duplicates.add(entry.name)
        else:
            seen.add(entry.name)
    undescribed: list[str] = []
    for entry in entries:
        if not entry.described and entry.name not in undescribed:
            undescribed.append(entry.name)
    if undescribed:
        _add(
            diagnostics,
            path,
            next(entry.line for entry in entries if entry.name == undescribed[0]),
            "DOC002",
            symbol,
            f"Describe Args: parameters: {', '.join(undescribed)}.",
        )
    if not result.valid:
        return
    documented = {entry.name for entry in entries}
    expected_set = set(expected)
    missing = [name for name in expected if name not in documented]
    unexpected = [entry.name for entry in entries if entry.name not in expected_set]
    if missing and unexpected:
        message = f"Align Args: with the signature. Missing: {', '.join(missing)}. Unexpected: {', '.join(dict.fromkeys(unexpected))}."
    elif missing:
        message = f"Document signature parameters in Args: {', '.join(missing)}."
    elif unexpected:
        message = f"Remove Args: entries that are not signature parameters: {', '.join(dict.fromkeys(unexpected))}."
    else:
        return
    _add(diagnostics, path, result.section.header.number, "DOC003", symbol, message)


def _contains_yield(node: ast.AST) -> bool:
    """Return whether a node contains yield in the current function scope.

    Args:
        node: Syntax node from the enclosing function body.

    Returns:
        True when yield or yield-from appears before entering a nested scope.
    """
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
        return False
    if isinstance(node, (ast.Yield, ast.YieldFrom)):
        return True
    return any(_contains_yield(child) for child in ast.iter_child_nodes(node))


def _is_generator(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Return whether a function yields values without descending into nested scopes."""
    return any(_contains_yield(statement) for statement in node.body)


def _contains_value_return(node: ast.AST) -> bool:
    """Return whether a function body explicitly returns a non-None value.

    Args:
        node: Syntax node from the enclosing function body.

    Returns:
        True when a return statement yields a non-None expression.
    """
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
        return False
    if isinstance(node, ast.Return) and node.value is not None:
        return not (isinstance(node.value, ast.Constant) and (node.value.value is None or node.value.value == "None"))
    return any(_contains_value_return(child) for child in ast.iter_child_nodes(node))


def _can_return_value(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    """Return whether a body or annotation explicitly permits a return value.

    Args:
        node: Function or method definition.

    Returns:
        True when the annotation allows data or the body returns a value.
    """
    annotation = node.returns
    if annotation is not None:
        if isinstance(annotation, ast.Constant):
            if annotation.value is None or annotation.value in {"None", "NoReturn", "Never"}:
                return False
            return True
        if isinstance(annotation, ast.Name) and annotation.id in {"None", "NoReturn", "Never"}:
            return False
        if isinstance(annotation, ast.Attribute) and annotation.attr in {"NoneType", "NoReturn", "Never"}:
            return False
        return True
    return any(_contains_value_return(statement) for statement in node.body)


def _check_return_sections(
    path: str,
    symbol: str,
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    sections: list[_SectionResult],
    diagnostics: list[Diagnostic],
) -> None:
    """Report explicit Returns and Yields conflicts with the callable kind.

    Args:
        path: Repository-relative POSIX path.
        symbol: Qualified callable name.
        node: Function or method definition.
        sections: Parsed Google sections.
        diagnostics: Mutable result list.
    """
    returns = next((item for item in sections if item.section.heading == "Returns"), None)
    yields = next((item for item in sections if item.section.heading == "Yields"), None)
    generator = _is_generator(node)
    if generator and returns is not None:
        _add(
            diagnostics,
            path,
            returns.section.header.number,
            "DOC006",
            symbol,
            "Use Yields: in generator docstrings.",
        )
    elif not generator and yields is not None:
        _add(
            diagnostics,
            path,
            yields.section.header.number,
            "DOC005",
            symbol,
            "Use Returns: in non-generator docstrings.",
        )
    elif not generator and returns is not None and not _can_return_value(node):
        _add(
            diagnostics,
            path,
            returns.section.header.number,
            "DOC005",
            symbol,
            "Use Returns: when the callable can produce a value.",
        )


def _normalized_prose(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def _check_prose(path, symbol, lines, sections, diagnostics):
    """Detect empty templates without rating writing style."""

    def report(line, rule, message, level="E0"):
        diagnostics.append(Diagnostic(path, line, rule, symbol, message, level))

    summary = _normalized_prose(lines[0].text)
    if summary in {"process the given data", "handle the specified operation", "perform the operation", "do the work"}:
        report(lines[0].number, "DOC015", "Describe the operation and observable outcome")
    for result in sections:
        if not result.valid:
            continue
        if result.section.heading == "Returns":
            description = _normalized_prose(" ".join(line.text for line in result.section.content))
            if description in {"the requested result", "the corresponding object", "the result"}:
                report(result.section.header.number, "DOC015", "Explain the returned representation and meaning")
        if result.section.heading != "Args":
            continue
        for entry in result.entries:
            prose = _normalized_prose(entry.description)
            if not prose:
                continue
            if prose.startswith("value supplied as ") or prose in {"the provided value", "the input parameter", "the corresponding object"}:
                report(entry.line, "DOC010", f"Replace the boilerplate for {entry.name} with its purpose")
            elif prose == _normalized_prose(entry.name):
                report(entry.line, "DOC009", f"Explain how {entry.name} is used")


def _check_function_sections(
    path: str,
    symbol: str,
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    bound_method: bool,
    sections: list[_SectionResult],
    diagnostics: list[Diagnostic],
    *,
    is_test_case: bool,
) -> None:
    """Check function Args and return documentation against its syntax.

    Args:
        path: Repository-relative POSIX path.
        symbol: Qualified callable name.
        node: Function or method definition.
        bound_method: Whether the callable belongs directly to a class scope.
        sections: Parsed Google sections.
        diagnostics: Mutable result list.
        is_test_case: Whether the callable is an exempt named test case.
    """
    expected = _signature_parameters(node, bound_method)
    args = next((item for item in sections if item.section.heading == "Args"), None)
    if args is not None:
        _check_args_entries(path, symbol, expected, args, diagnostics)
    elif not is_test_case and not _is_simple_property(node) and _requires_args_section(node, expected):
        _add(
            diagnostics,
            path,
            node.lineno,
            "DOC002",
            symbol,
            f"Add Args: entries for business parameters: {', '.join(expected)}.",
        )
    _check_return_sections(path, symbol, node, sections, diagnostics)


def _check_module(path: str, tree: ast.Module, diagnostics: list[Diagnostic]) -> None:
    """Check the module docstring summary, format, and language.

    Args:
        path: Repository-relative POSIX path.
        tree: Parsed module syntax tree.
        diagnostics: Mutable result list.
    """
    symbol = "<module>"
    lines = _documentation_lines(tree)
    if lines:
        _check_language(path, symbol, lines, diagnostics)
    if not _has_summary(lines):
        _add(
            diagnostics,
            path,
            1,
            "DOC001",
            symbol,
            "Add a one-line English module summary.",
        )
        return
    _check_summary_format(path, symbol, lines, diagnostics)
    _collect_sections(path, symbol, lines, diagnostics)


def _check_class(
    path: str,
    symbol: str,
    node: ast.ClassDef,
    diagnostics: list[Diagnostic],
) -> None:
    """Check a class docstring summary, format, and language.

    Args:
        path: Repository-relative POSIX path.
        symbol: Qualified class name.
        node: Class definition.
        diagnostics: Mutable result list.
    """
    lines = _documentation_lines(node)
    if lines:
        _check_language(path, symbol, lines, diagnostics)
    if not _has_summary(lines):
        _add(
            diagnostics,
            path,
            node.lineno,
            "DOC001",
            symbol,
            "Add a one-line English class summary.",
        )
        return
    _check_summary_format(path, symbol, lines, diagnostics)
    _collect_sections(path, symbol, lines, diagnostics)


def _check_function(
    path: str,
    symbol: str,
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    diagnostics: list[Diagnostic],
    *,
    bound_method: bool,
    is_test_file: bool,
) -> None:
    """Check one function or method and its documentation sections.

    Args:
        path: Repository-relative POSIX path.
        symbol: Qualified callable name.
        node: Function or method definition.
        diagnostics: Mutable result list.
        bound_method: Whether the callable belongs directly to a class scope.
        is_test_file: Whether the source file is collected as a test module.
    """
    is_test_case = is_test_file and node.name.startswith("test_")
    exempt_summary = is_test_case or _is_simple_property(node)
    lines = _documentation_lines(node)
    if lines:
        _check_language(path, symbol, lines, diagnostics)
    if not _has_summary(lines):
        if not exempt_summary:
            _add(
                diagnostics,
                path,
                node.lineno,
                "DOC001",
                symbol,
                "Add a one-line English function summary.",
            )
        elif lines:
            _add(
                diagnostics,
                path,
                node.lineno,
                "DOC007",
                symbol,
                "Start the docstring with a one-line summary.",
            )
        return
    _check_summary_format(path, symbol, lines, diagnostics)
    sections = _collect_sections(path, symbol, lines, diagnostics)
    _check_prose(path, symbol, lines, sections, diagnostics)
    _check_function_sections(
        path,
        symbol,
        node,
        bound_method,
        sections,
        diagnostics,
        is_test_case=is_test_case,
    )


def _qualified(scope: str, name: str) -> str:
    """Join an enclosing qualified scope and a definition name."""
    return f"{scope}.{name}" if scope else name


def _is_test_file(path: str) -> bool:
    """Identify pytest-style test modules from their repository path.

    Args:
        path: Repository-relative POSIX path.

    Returns:
        True when the module belongs to a tests tree or uses a test filename.
    """
    name = path.rsplit("/", 1)[-1]
    return path.startswith("tests/") or "/tests/" in path or (name.startswith("test_") and name.endswith(".py"))


def _walk_definitions(
    node: ast.AST,
    path: str,
    scope: str,
    diagnostics: list[Diagnostic],
    *,
    in_class: bool,
    is_test_file: bool,
) -> None:
    """Walk nested definitions while tracking class and qualified-name scopes.

    Args:
        node: Current module statement or nested syntax node.
        path: Repository-relative POSIX path.
        scope: Enclosing qualified symbol name.
        diagnostics: Mutable result list.
        in_class: Whether direct definitions belong to a class body.
        is_test_file: Whether the module is a test file.
    """
    if isinstance(node, ast.ClassDef):
        symbol = _qualified(scope, node.name)
        _check_class(path, symbol, node, diagnostics)
        for child in node.body:
            _walk_definitions(
                child,
                path,
                symbol,
                diagnostics,
                in_class=True,
                is_test_file=is_test_file,
            )
        return
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        symbol = _qualified(scope, node.name)
        _check_function(
            path,
            symbol,
            node,
            diagnostics,
            bound_method=in_class,
            is_test_file=is_test_file,
        )
        for child in node.body:
            _walk_definitions(
                child,
                path,
                symbol,
                diagnostics,
                in_class=False,
                is_test_file=is_test_file,
            )
        return
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.stmt, ast.ExceptHandler, ast.match_case)):
            _walk_definitions(
                child,
                path,
                scope,
                diagnostics,
                in_class=in_class,
                is_test_file=is_test_file,
            )


def check_docstrings(path: str, tree: ast.Module) -> list[Diagnostic]:
    """Return DOC001-DOC015 diagnostics for one parsed Python module.

    Args:
        path: Repository-relative POSIX path used in diagnostics.
        tree: Parsed Python module syntax tree.

    Returns:
        Diagnostics ordered by line, rule, symbol, and message.
    """
    diagnostics: list[Diagnostic] = []
    _check_module(path, tree, diagnostics)
    is_test_file = _is_test_file(path)
    for statement in tree.body:
        _walk_definitions(
            statement,
            path,
            "",
            diagnostics,
            in_class=False,
            is_test_file=is_test_file,
        )
    diagnostics.sort(key=lambda item: (item.line, item.rule, item.symbol, item.message))
    return diagnostics
