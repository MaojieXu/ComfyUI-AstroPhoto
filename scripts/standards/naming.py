"""Check the semantic parts of identifiers independently from their spelling."""

import json
import re
from pathlib import Path

from .inference import RESOURCES

ACTIONS = frozenset(
    """
acquire activate add allocate append apply archive assert attach await begin bind build cache calculate cancel capture change check choose classify
clear close collect commit compare complete compute configure connect construct convert copy create crop decode delete denoise describe detach detect
dispatch download drop emit encode ensure enter estimate evaluate expand export extract fetch filter finalize find finish flush format generate get
group import initialize inspect install join launch link list load locate lock log lookup make map mark measure merge migrate move normalize notify
invoke open parse plan prepare probe process project prune publish query raise read receive record recover register release remove rename render replace report
request reset resolve restore retain retry return rollback rotate run sanitize save scan schedule select send serialize set shutdown sort split stage
start stop store stream stretch submit subscribe sync translate try unpack update validate verify wait watch wrap write
""".split()
)
PREDICATES = frozenset("is has can should".split())
PLACEHOLDERS = frozenset(
    "stuff something anything misc general common helper helpers utils util blah foo bar baz xxx abc tmp temp obj flag dummy whatever some logic thing".split()
)
ROLES = frozenset(
    """
extension action adapter agent application array base binding block buffer builder cache callback catalog change client code codec command component config
configuration connection context contract control controller cursor data database decoder definition descriptor document driver encoder engine entry
environment error event evidence exception executor factory failure field file filter form handler header hint identity image index info input inspector
instance interface item job key layout limit limits listener loader location lock log manager map matrix metadata mixin mode model name node object
operation options output page parameters parser patch path paths payload plan policy pool port preferences preview probe processor profile program
protocol provider queue reader receipt record reference registry renderer repository request resource response result runner scheduler schema scope
selector serializer server service session settings snapshot source spec state status storage store stream target tensor token transaction type validator
value version viewer worker wrapper writer
""".split()
)
ABBREVIATIONS = frozenset(
    "mgr cfg ctx req resp res db tmp str num cnt btn val params dirent fn func arg obj exc err idx src dst msg".split()
)
VOCABULARY = json.loads(Path(__file__).with_name("vocabulary.json").read_text(encoding="utf-8"))
SNAKE = re.compile(r"_?[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
UPPER = re.compile(r"_?[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*")
PASCAL = re.compile(r"_?[A-Z][A-Za-z0-9]*")
DIRECTIONS = tuple(tuple(pair) for pair in VOCABULARY["directions"].values())
NUMERIC_PLACEHOLDERS = frozenset(VOCABULARY["numericPlaceholders"]) | {"data", "temp", "obj", "tmp", "value", "var", "item", "result"}
UNIT_LOOKUP = {alias: unit for unit, aliases in VOCABULARY["units"].items() for alias in aliases}
GENERIC = frozenset("data value object result logic stuff things task info items item values".split())
PATH_ENDINGS = frozenset("path paths dir root directory".split())
STREAM_ENDINGS = frozenset({"handle", "stream"})
PATH_HINTS = frozenset({"Path", "PurePath", "WindowsPath", "PosixPath", "PathLike"})
STREAM_HINTS = frozenset({"BinaryIO", "TextIO", "IO", "BufferedReader", "BufferedWriter"})
UNIT_WORDS = frozenset("timeout duration elapsed latency delay interval".split())
AMBIGUOUS = frozenset("handle process run execute do manage".split())
TIME_UNITS = {"seconds", "ms", "ns"}


def split_identifier_words(name: str) -> list[str]:
    """Split snake case, Pascal case and initialisms without counting privacy markers."""
    normalized = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name.strip("_"))
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", normalized).lower().split("_")


def check_word_quality(words: list[str]):
    """Reject filler, unexplained numeric suffixes and repeated roles."""
    if not words or not words[-1]:
        return "NAM023", "Missing object"
    if set(words) & PLACEHOLDERS or any(word[-1:].isdigit() and word.rstrip("0123456789") in NUMERIC_PLACEHOLDERS for word in words):
        return "NAM025", "Replace placeholder with the actual subject or purpose"
    if any(a == b for a, b in zip(words, words[1:], strict=False)):
        return "NAM026", "Repeated domain or role"
    if set(words) & ABBREVIATIONS or any(len(word) == 1 and word not in {"x", "y", "z", "r", "g", "b"} for word in words):
        return "NAM027", "Spell out the abbreviated business term"
    return None


def check_callable_name(name: str, *, method: bool = False, test: bool = False, returns: str = ""):
    """Require action, meaningful qualifier and object, or a predicate with a proposition."""
    if not SNAKE.fullmatch(name):
        return "NAM002" if method else "NAM001", "Expected snake_case"
    words = split_identifier_words(name)
    if test:
        if words[0] != "test" or len(words) < 4 or check_word_quality(words[1:]):
            return "NAM018", "Use test_<subject>_<scenario>_<observable outcome>"
        return None
    if problem := check_word_quality(words):
        return problem
    action = words[0]
    predicate = action in PREDICATES
    if action in AMBIGUOUS and words[-1] in GENERIC:
        return "NAM025", "Use a concrete action and a business object"
    if action not in ACTIONS and not predicate:
        return ("NAM021" if action in ROLES else "NAM024"), "Expected a registered action or predicate"
    if len(words) < 3:
        return ("NAM028" if name.startswith("_") else "NAM023" if len(words) == 1 else "NAM022"), "Use action + qualifier + object"
    if words[1] in GENERIC and words[-1] in GENERIC or words[-1] in {"stuff", "logic", "something"}:
        return "NAM025", "Generic qualifiers do not distinguish the object"
    if predicate and returns in {"NoneType", "None", "str", "bytes", "int", "float", "dict", "list", "Path"}:
        return "NAM030", "A predicate cannot return " + returns
    if returns == "bool" and not predicate and action in {"get", "check", "find", "validate", "read", "load", "fetch"}:
        return "NAM029", "Name the decision with is, has, can or should"
    return None


def check_type_name(name: str, kind: str):
    """Use the type's responsibility and model role to validate its last term."""
    words = split_identifier_words(name)
    if kind == "generic":
        if name not in {"T", "TKey", "TValue"} and not (
            name.startswith("T") and PASCAL.fullmatch(name[1:]) and len(split_identifier_words(name[1:])) >= 2
        ):
            return "NAM014", "Use T or T<Subject><Role>"
        return None
    if not PASCAL.fullmatch(name):
        return "NAM008" if name.startswith("_") else "NAM006", "Expected PascalCase"
    if problem := check_word_quality(words):
        return problem
    if kind == "record" and words[-1] not in {
        "record",
        "payload",
        "document",
        "fields",
        "request",
        "response",
        "options",
        "metadata",
        "snapshot",
        "result",
        "schema",
    }:
        return "NAM031", "A typed mapping needs a record or transport role"
    if kind == "exception" and words[-1] != "error":
        return "NAM012", "Use Subject + Failure + Error"
    if len(words) < 3:
        return {"enum": "NAM010", "alias": "NAM013", "exception": "NAM012"}.get(kind, "NAM006"), "Use Subject + Responsibility + Role"
    if kind == "enum" and words[-1] not in {
        "scope",
        "type",
        "mode",
        "role",
        "status",
        "kind",
        "code",
        "category",
        "state",
        "reason",
        "action",
        "level",
        "phase",
        "format",
        "policy",
        "unit",
        "origin",
        "direction",
    }:
        return "NAM010", "Enum must name the dimension it classifies"
    if kind == "alias" and words[-1] not in ROLES | {
        "id",
        "bytes",
        "index",
        "count",
        "kind",
        "alias",
        "fields",
        "args",
        "pair",
        "values",
    }:
        return "NAM013", "Describe the aliased representation"
    if kind not in {"alias", "enum", "entity", "record"} and words[-1] not in ROLES:
        return "NAM006", "Class must name its role"
    if kind == "interface" and words[-1] in {"manager", "object", "data", "model"}:
        return "NAM032", "Name a specific capability or protocol"
    return None


def check_binding_name(name: str, kind: str, hint: str = ""):
    """Validate role, unit and representation of one named binding."""
    constant = kind in {"constant", "enum_member"}
    rule = {
        "parameter": "NAM004",
        "constant": "NAM005",
        "enum_member": "NAM011",
        "member": "NAM033",
        "fixture": "NAM034",
        "callback": "NAM035",
        "event": "NAM036",
        "node": "NAM037",
        "collection": "NAM038",
        "mapping": "NAM039",
    }.get(kind, "NAM003")
    if not (UPPER if constant else SNAKE).fullmatch(name):
        return rule, "Expected UPPER_SNAKE_CASE" if constant else "Expected snake_case"
    words = split_identifier_words(name)
    if problem := check_word_quality(words):
        return problem
    if kind == "enum_member":
        return None  # The owning enum supplies subject and dimension.
    if kind == "constant" and words == ["limit"]:
        return "NAM041", "Specify constraint, subject and unit"
    if len(words) < 3:
        return rule, "Missing subject, purpose or object for " + kind
    if tuple(words[:2]) in DIRECTIONS or tuple(reversed(words[:2])) in DIRECTIONS:
        return "NAM043", "Disambiguate the direction of this binding"
    if words[-1] in GENERIC and words[-2] in GENERIC:
        return "NAM025", "Specify the actual representation or operation"
    if hint == "bool" and words[0] not in PREDICATES:
        if words[-1] in VOCABULARY["lifecycle"]:
            return "NAM009", "Identify whose lifecycle stage this predicate describes"
        return "NAM009", "Use is/has/can/should + subject + condition"
    if hint == "path|stream" and not (
        (words[-1] in PATH_ENDINGS and STREAM_ENDINGS.intersection(words[:-1]))
        or (words[-1] in STREAM_ENDINGS and PATH_ENDINGS.intersection(words[:-1]))
    ):
        return "NAM040", "Identify both the filesystem path and the open stream or handle"
    if hint in PATH_HINTS and words[-1] not in PATH_ENDINGS:
        return "NAM040", "Distinguish a filesystem path, dir or root from a relative key"
    if hint in STREAM_HINTS and words[-1] not in STREAM_ENDINGS:
        return "NAM040", "Identify the stream or handle"
    if hint in {"int", "float", "number"} or not hint:
        if "bytes" in words and words[-1] in {"seconds", "pixels", "ns", "ms"}:
            return "NAM041", "Inconsistent size and time or pixel units"
        for word in UNIT_WORDS.intersection(words):
            if words[-1] not in TIME_UNITS:
                return "NAM041", "Include seconds, ms or ns for " + word
        if words[-1] in {
            "capacity",
            "budget",
            "size",
            "width",
            "height",
            "length",
            "limit",
            "distance",
            "temperature",
            "angle",
            "exposure",
        }:
            return "NAM041", "Add the measured unit or count"
    if kind == "collection" and not (
        words[-1].endswith("s")
        or words[-1] in {"queue", "set", "list", "group", "collection", "history", "array", "buffer", "index", "batch", "metadata"}
    ):
        return rule, "Name the collection in the plural or give its container role"
    if kind == "mapping" and not (
        ("by" in words[1:-1] and len(words) >= 4)
        or words[-1] in {"map", "mapping", "index", "lookup", "registry", "dictionary", "catalog", "cache"}
    ):
        return rule, "Name a keyed lookup as <subject>_<values>_by_<key>"
    if kind == "callback" and words[-1] not in {
        "callback",
        "listener",
        "handler",
        "factory",
        "provider",
        "validator",
        "reader",
        "writer",
        "resolver",
        "operation",
        "function",
        "action",
        "predicate",
        "processor",
    }:
        return rule, "Identify the callable role"
    if kind == "event" and not (words[-1].endswith("ed") or words[-1] in {"event", "signal", "ready", "started", "sent", "done", "lost"}):
        return rule, "Name a fact, signal or event"
    if kind == "node" and words[-1] not in {"parameter", "input", "output", "definition", "spec", "port", "control"}:
        return rule, "Name the declared node port, parameter or definition"
    return None


def word_issues(name):
    """Reject filler and repeated phrases regardless of declaration kind."""
    words = split_identifier_words(name)
    spelling = "_".join(words)
    if any(spelling == term or spelling.endswith("_" + term) for term in VOCABULARY["fillerEndings"]):
        yield "SEM001", "Replace filler with a concrete quantity, representation or role"
    elif len(words) >= 2 and set(words[-2:]) <= GENERIC:
        yield "SEM002", "Two generic roles do not identify the business object"
    if len(words) >= 4 and words[:2] == words[2:4]:
        yield "SEM004", "Repeated subject and qualifier"


def binding_issues(name, fact):
    """Report only explicit representation and unit contradictions."""
    words = split_identifier_words(name)
    suffix = words[-1]
    role = fact.role
    if role in {"array", "tensor", "zarr_array", "group"}:
        representation = "array" if role == "zarr_array" else role
        if suffix in {"tensor", "array", "group", "reference", "shape", "dtype"} and suffix != representation:
            yield "ARR001", f"{fact.origin} supplies {role}, inconsistent with '{suffix}'", "E1"
    if (role == "elements" and ({"pixel", "pixels", "frames", "bytes"} & set(words[-2:]))) or (
        role in {"shape", "dtype"} and suffix in {"array", "tensor", "count", "pixels", "bytes", "shape", "dtype"} and suffix != role
    ):
        yield "ARR002", f"{fact.origin} describes {role}, not a pixel measurement or image buffer", "E1"
    if role in RESOURCES.values():
        conflict = suffix != role and not (role == "stream" and suffix == "handle")
    elif role.startswith("list:"):
        conflict = role[5:] in RESOURCES.values() and suffix not in {role[5:] + "s", "list", "queue", "group"}
    else:
        conflict = (role == "path" and suffix not in PATH_ENDINGS) or (
            role in {"array", "tensor"} and suffix in {"record", "path", "handle", "stream", "count"}
        )
    if conflict:
        yield "SEM003", f"{fact.origin} supplies {role}, inconsistent with '{suffix}'", "E1"
    if suffix == role and len(words) > 1 and "_".join(words[-2:]) in VOCABULARY["conflictingRoles"]:
        if role == "transaction" and fact.origin.startswith("connection."):
            yield "SEM003", f"{fact.origin} creates a transaction, not a session transaction", "E1"
    units = VOCABULARY["units"]
    if fact.unit in units and suffix in UNIT_LOOKUP and UNIT_LOOKUP[suffix] != fact.unit:
        yield "UNT001", f"{fact.origin} returns {fact.unit}, not {suffix}", "E1"
