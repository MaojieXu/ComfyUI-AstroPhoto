"""Check owned protocol declarations and resolvable dynamic names."""

import ast
import re

from .database import class_fields, keyword

WIRE_KEY = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
ERROR_KEY = re.compile(r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*")
ENVIRONMENT_KEY = re.compile(r"ASTROPHOTO_[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*")
SYSTEM_KEYS = {
    "DBUS_SESSION_BUS_ADDRESS",
    "PATH",
    "HOME",
    "USERPROFILE",
    "SYSTEMROOT",
    "TEMP",
    "TMP",
    "APPDATA",
    "LOCALAPPDATA",
    "ProgramFiles",
    "ProgramFiles(x86)",
    "ProgramW6432",
}
MCP_RESERVED = {"usage_guide", "list_tool_categories", "list_category_tools", "call_tool"}
NODE_DESCRIPTOR_TYPES = {"NodeInputPort", "NodeOutputPort", "NodeParameterDescriptor"}


def check_key(target, name, report, pattern=WIRE_KEY):
    if name is not None and not pattern.fullmatch(name):
        report(target, name, ("API001", "Unexpected spelling for a public protocol identifier"))


def check_duplicate(target, name, seen, report):
    if name in seen:
        report(target, name, ("API002", "Duplicate public name in this scope"))
    seen.add(name)


def model_field_aliases(annotation, value, facts, *, implicit_field):
    """Return aliases by direction, an empty map for a plain field, or None for a non-field."""
    declarations = []
    if isinstance(annotation, ast.Subscript):
        origin = facts.qualified(annotation.value)
        if origin in {"ClassVar", "typing.ClassVar", "typing_extensions.ClassVar"}:
            return None
        if origin in {"Annotated", "typing.Annotated", "typing_extensions.Annotated"} and isinstance(annotation.slice, ast.Tuple):
            declarations.extend(annotation.slice.elts[1:])
    declarations.append(value)
    aliases = {} if implicit_field else None
    for declaration in declarations:
        if isinstance(declaration, ast.Call) and facts.qualified(declaration.func) in {"Field", "pydantic.Field", "pydantic.fields.Field"}:
            if aliases is None:
                aliases = {}
            for direction in ("validation_alias", "serialization_alias"):
                key = keyword(declaration, direction) or keyword(declaration, "alias")
                if key is not None:
                    aliases[direction] = key
    return aliases


def check_model_fields(node, facts, report):
    """Keep validation and serialization namespaces independent."""
    seen = {"validation_alias": set(), "serialization_alias": set()}
    model = any(
        facts.qualified(base).endswith(("BaseModel", "InputModel", "OutputModel", "QueryModel", "BaseSettings")) for base in node.bases
    )
    annotations = {statement.target: statement.annotation for statement in node.body if isinstance(statement, ast.AnnAssign)}
    error_codes = set()
    for target, value in class_fields(node):
        if node.name.endswith(("ErrorCode", "ErrorCategory")) and target.id.isupper():
            literal = value.elts[0] if isinstance(value, ast.Tuple) and value.elts else value
            code = facts.string(literal)
            if code is not None:
                check_key(literal, code, report, ERROR_KEY if node.name.endswith("ErrorCode") else WIRE_KEY)
                check_duplicate(literal, code, error_codes, report)
        implicit_field = model and target in annotations and not target.id.startswith("_")
        aliases = model_field_aliases(annotations.get(target), value, facts, implicit_field=implicit_field)
        if aliases is None:
            continue
        checked_keys = set()
        conflicts = set()
        for direction, names in seen.items():
            key = aliases.get(direction)
            name = facts.string(key) if key else target.id
            if name is None:
                continue
            if key and key not in checked_keys:
                check_key(key, name, report, ENVIRONMENT_KEY if name.startswith("ASTROPHOTO_") else WIRE_KEY)
                checked_keys.add(key)
            if name in names and name not in conflicts:
                report(key or target, name, ("API002", f"Duplicate {direction} in this model"))
                conflicts.add(name)
            names.add(name)


def module_exports(tree):
    """Collect definite top-level bindings without resolving external modules."""
    names = set()
    for statement in tree.body:
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if statement.name == "__getattr__":
                return None
            names.add(statement.name)
        elif isinstance(statement, (ast.Import, ast.ImportFrom)):
            for alias in statement.names:
                if alias.name == "*":
                    return None
                names.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(statement, ast.TypeAlias):
            names.add(statement.name.id)
        elif isinstance(statement, (ast.Assign, ast.AnnAssign)):
            names.update(child.id for child in ast.walk(statement) if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store))
        elif not isinstance(statement, (ast.Expr, ast.Pass)):
            return None
    return names


def check_dynamic_names(target, value, facts, exports, report):
    if isinstance(value, ast.Dict):
        items = value.keys
    elif isinstance(value, (ast.Tuple, ast.List, ast.Set)):
        items = value.elts
    else:
        items = [value]
    names = set()
    for item in items:
        name = facts.string(item)
        if name is None:
            continue
        check_duplicate(item, name, names, report)
        if target == "__all__":
            if not name.isidentifier() or (exports is not None and name not in exports):
                report(item, name, ("API004", "Export must resolve to a module binding"))
        elif not name.isidentifier() or not name.isascii() or name.lower() != name:
            report(item, name, ("API004", "Use snake_case for a project-owned attribute"))


NODE_RESERVED = {"astrophoto_canvas_id", "astrophoto_preview", "astrophoto_frame", "astrophoto_readonly", "astrophoto_view"}


def check_node_declaration(node, facts, report):
    """Inputs and parameters share a namespace. Outputs are independent."""
    inputs = set()
    outputs = set()
    for group, names in (("declared_input_ports", inputs), ("declared_parameter_descriptors", inputs), ("declared_output_ports", outputs)):
        items = keyword(node, group)
        if not isinstance(items, (ast.Tuple, ast.List)):
            continue
        for descriptor in items.elts:
            if isinstance(descriptor, ast.Call):
                name = port_name(descriptor, facts)
            elif isinstance(descriptor, ast.Name):
                binding = facts.lookup(descriptor.id)
                name = binding.origin if binding.role == "node_port" else None
            else:
                continue
            if name is not None:
                if names is inputs and name in NODE_RESERVED:
                    report(descriptor, name, ("API003", "Reserved host input name"))
                check_duplicate(descriptor, name, names, report)


def port_name(call, facts):
    if NODE_DESCRIPTOR_TYPES.isdisjoint(facts.qualified(call.func).split(".")):
        return None
    for argument in call.keywords:
        if argument.arg in {"node_port_identifier", "declared_port_identifier", "declared_parameter_identifier"}:
            return facts.string(argument.value)
    return facts.string(call.args[0]) if call.args else None


def check_protocol_call(node, facts, report):
    function = facts.qualified(node.func)
    if function.split(".")[-1] == "HostNodeDefinition":
        check_node_declaration(node, facts, report)
    if function == "type" and len(node.args) == 3:
        check_key(node.args[0], facts.string(node.args[0]), report, re.compile(r"_?[A-Z][A-Za-z0-9]*"))
    if function in {"getattr", "setattr", "delattr", "hasattr"} and len(node.args) >= 2:
        owner = node.args[0]
        if isinstance(owner, ast.Name) and owner.id in {"self", "cls"}:
            check_dynamic_names("attribute", node.args[1], facts, None, report)
    if function in {"Query", "Path", "fastapi.Query", "fastapi.Path"}:
        alias = keyword(node, "alias")
        check_key(alias, facts.string(alias), report)
    if node.args and not NODE_DESCRIPTOR_TYPES.isdisjoint(function.split(".")):
        check_key(node.args[0], facts.string(node.args[0]), report)
    for argument in node.keywords:
        name = facts.string(argument.value)
        if name is None:
            continue
        if argument.arg == "route_path_template":
            seen = set()
            for placeholder in re.findall(r"\{([^}:]*)(?::[^}]*)?\}", name):
                check_key(argument, placeholder, report)
                check_duplicate(argument, placeholder, seen, report)
        elif argument.arg in {"public_operation_name", "storage_operation_name"}:
            check_key(argument, name, report)
            if name in MCP_RESERVED:
                report(argument, name, ("API003", "This MCP name is reserved by the discovery interface"))
        elif argument.arg == "node_type_identifier":
            check_key(argument, name, report, re.compile(r"[A-Z][a-zA-Z0-9]*"))
        elif argument.arg in {"public_tool_name", "public_category_name"}:
            check_key(argument, name, report)
        elif argument.arg in {"node_port_identifier", "declared_port_identifier", "declared_parameter_identifier"}:
            check_key(argument, name, report)
