"""A bounded subset of local Markdown references. No resource is opened."""

from __future__ import annotations

import posixpath
import re
from urllib.parse import unquote

_FENCE = re.compile(r"^ {0,3}(\x60{3,}|~{3,})")
_REF = re.compile(r"(?<!\\)\[([^\[\]\n]{0,512})\]")
_DEF = re.compile(r"^ {0,3}\[([^\[\]]{1,512})\]:\s*(.*)$")
_TITLE = r'(?:\s+(?:"[^"\n]*"|\'[^\'\n]*\'|\([^()\n]*\)))?\s*'


def visible_lines(text: str):
    fence = None
    comment = False
    for n, line in enumerate(text.splitlines(), 1):
        if fence:
            if re.fullmatch(r" {0,3}" + re.escape(fence[0]) + "{" + str(len(fence)) + ",}[ \t]*", line):
                fence = None
            continue
        if match := _FENCE.match(line):
            fence = match[1]
            continue
        if line.startswith(("    ", "\t")):
            continue
        if comment:
            _, end, line = line.partition("-->")
            if not end:
                continue
            comment = False
        line = re.sub(r"<!--.*?-->", "", line)
        if "<!--" in line:
            line = line.partition("<!--")[0]
            comment = True
        line = re.sub(r"(\x60+)[^\x60\n]+\1", "", line)
        yield n, line


def destination(raw, inline):
    # Balanced parentheses and quoted titles, including a parenthesis in a Japanese filename.
    raw = raw[:4096].lstrip()
    if raw.startswith("<"):
        end = raw.find(">", 1)
        if end < 0:
            return None
        url = raw[1:end]
        tail = raw[end + 1 :]
    else:
        depth = end = 0
        while end < len(raw):
            c = raw[end]
            if c == "\\" and end + 1 < len(raw):
                end += 2
                continue
            if c.isspace():
                break
            if c == "(":
                depth += 1
            if c == ")":
                if not depth:
                    break
                depth -= 1
            end += 1
        if depth:
            return None
        url, tail = raw[:end], raw[end:]
    if not re.match(_TITLE + (r"\)" if inline else r"$"), tail):
        return None
    return re.sub(r"\\([()\\<> ])", r"\1", url)


def ref_key(s):
    return " ".join(s.split()).casefold()


def links(name, text, keys):
    """A mention is not a dependency. References only warrant reviewing the named output."""
    defs = {}
    lines = list(visible_lines(text))
    for n, line in lines:
        if (m := _DEF.match(line)) and (url := destination(m[2], False)):
            defs.setdefault(ref_key(m[1]), (url, n))
    for line_no, line in lines:
        if _DEF.match(line):
            continue
        used = 0
        for m in _REF.finditer(line):
            if m.start() < used:
                continue
            end = m.end()
            defline = None
            if line.startswith("(", end):
                raw = destination(line[end + 1 : end + 4097], True)
            else:
                ref = _REF.match(line, end)
                if ref:
                    used = ref.end()
                key = ref_key((ref[1] if ref else "") or m[1])
                raw, defline = defs.get(key, (None, None))
            if not raw:
                continue
            path = unquote(raw.split("#", 1)[0].split("?", 1)[0])
            if not path or path.startswith(("#", "/")) or re.match("^[a-zA-Z][a-zA-Z0-9+.-]*:", path):
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), path))
            if target != name and target in keys:
                hit = {"source": target, "target": name, "line": line_no}
                if defline:
                    hit["definition"] = defline
                yield hit
