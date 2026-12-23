"""Attribute physical lines and changes to their closest lexical owner."""

import hashlib


def body(lines, symbol, children):
    """Keep caller text on mixed lines while removing the bodies of nested declarations."""
    start, end = symbol["start"], symbol["end"]
    region = lines[start - 1 : end]
    region[-1] = region[-1][: symbol["end_col"]]
    region[0] = b" " * symbol["start_col"] + region[0][symbol["start_col"] :]
    touched = set()
    for child in reversed(children):
        first, last = child["start"] - start, child["end"] - start
        touched.update(range(first, last + 1))
        prefix, suffix = region[first][: child["start_col"]], region[last][child["end_col"] :]
        if first == last:
            region[first] = prefix + suffix
        else:
            region[first], region[last] = prefix, suffix
            for line in range(first + 1, last):
                region[line] = b""
    return [line for i, line in enumerate(region) if i not in touched or line.strip(b" \t;,")]


def fingerprint_symbols(row, source):
    """Use byte columns for both parsers and ignore line shifts outside declarations."""
    lines = source.encode().splitlines() or [b""]
    file = dict(start=1, start_col=0, end=len(lines), end_col=len(lines[-1]))
    symbols = [*row["functions"], *row.get("classes", [])]
    stack = [file]
    for symbol in sorted(symbols, key=lambda s: (s["start"], s["start_col"], -s["end"], -s["end_col"])):
        while (symbol["start"], symbol["start_col"]) >= (stack[-1]["end"], stack[-1]["end_col"]):
            stack.pop()
        stack[-1].setdefault("nested", []).append(symbol)
        stack.append(symbol)
    for owner in [file, *symbols]:
        own = body(lines, owner, owner.pop("nested", []))
        if owner is file:
            own = [line.strip() for line in own if line.strip()]
        owner["self_length"] = len(own)
        owner["digest"] = hashlib.sha256(b"\n".join([(owner.get("doc") or "").encode(), *own])).hexdigest()
    row["top_digest"] = file["digest"]
