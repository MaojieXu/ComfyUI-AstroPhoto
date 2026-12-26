"""Check explicit SQLAlchemy names without importing the declared models."""

import ast
import re

SQL_NAME = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
PREFIXES = {
    "PrimaryKeyConstraint": "pk",
    "ForeignKey": "fk",
    "ForeignKeyConstraint": "fk",
    "UniqueConstraint": "uq",
    "CheckConstraint": "ck",
    "ExcludeConstraint": "ex",
    "Index": "ix",
}


def class_fields(node):
    """Yield direct fields only, excluding methods and nested classes."""
    for statement in node.body:
        if isinstance(statement, (ast.Assign, ast.AnnAssign)):
            for target in statement.targets if isinstance(statement, ast.Assign) else [statement.target]:
                if isinstance(target, ast.Name):
                    yield target, statement.value


def keyword(call, name):
    return next((item.value for item in call.keywords if item.arg == name), None)


def check_database_class(node, fields, facts, report):
    """Separate identifier spelling from column and constraint semantics."""
    if not node.name.endswith("Record"):
        report(node, node.name, ("DBN001", "End a mapped ORM class with Record"))
    table = facts.string(fields["__tablename__"])
    claimed = {"column": set(), "constraint": set(), "relation": set()}

    def claim(target, name, namespace):
        if len(name.encode("utf8")) > 63 or not SQL_NAME.fullmatch(name):
            report(target, name, ("DBN002", "Use lowercase ASCII snake_case within PostgreSQL's 63-byte identifier limit"))
        if name in claimed[namespace]:
            report(target, name, ("DBN005", f"Duplicate explicit {namespace} name"))
        claimed[namespace].add(name)

    if table is not None:
        claim(fields["__tablename__"], table, "relation")
        if table.startswith("tbl_") or table.endswith("_table"):
            report(fields["__tablename__"], table, ("DBN002", "Name the collection without a table marker"))

    for statement in node.body:
        if not isinstance(statement, ast.AnnAssign) or not isinstance(statement.target, ast.Name):
            continue
        annotation = statement.annotation
        if (
            isinstance(annotation, ast.Subscript)
            and facts.qualified(annotation.value).split(".")[-1] == "Mapped"
            and statement.value is None
        ):
            claim(statement.target, statement.target.id, "column")

    for target, value in class_fields(node):
        if not value:
            continue
        if isinstance(value, ast.Call) and facts.qualified(value.func).split(".")[-1] in {"mapped_column", "Column"}:
            explicit = keyword(value, "name") or (value.args[0] if value.args else None)
            column = facts.string(explicit)
            claim(explicit if column is not None else target, target.id if column is None else column, "column")
            if column is not None and column != target.id:
                report(target, target.id, ("DBN003", f"Mapped attribute must match column {column!r}", "E1"))
        for call in ast.walk(value):
            if not isinstance(call, ast.Call):
                continue
            kind = facts.qualified(call.func).split(".")[-1]
            if kind not in PREFIXES:
                continue
            name_node = keyword(call, "name")
            if kind == "Index" and call.args:
                name_node = call.args[0]
            name = facts.string(name_node)
            if name is None:
                continue  # Final generated names require the registered metadata.
            prefix = PREFIXES[kind]
            if kind == "Index":
                claim(name_node, name, "relation")
                unique = keyword(call, "unique")
                if unique is not None:
                    if not isinstance(unique, ast.Constant) or not isinstance(unique.value, bool):
                        continue
                    if unique.value:
                        prefix = "ux"
            else:
                claim(name_node, name, "constraint")
                if prefix in {"pk", "uq", "ex"}:
                    claim_relation = claimed["relation"]
                    if name in claim_relation:
                        report(name_node, name, ("DBN005", "Constraint index conflicts with a relation"))
                    claim_relation.add(name)
            if table is None:
                continue
            root = f"{prefix}_{table}"
            matches = name == root if prefix == "pk" else name.startswith(root + "_") and len(name) > len(root) + 1
            if matches:
                continue
            expected = root if prefix == "pk" else root + "_<purpose>"
            report(name_node, name, ("DBN004", f"Expected {expected} for {kind}", "E1"))
