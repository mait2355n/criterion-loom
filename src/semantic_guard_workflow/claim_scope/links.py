"""Record who supplied a binding separately from who spoke the words.

An explicit cross-reference is a deliberately small notation. A repeated
utterance and a table assigning it to a subject are distinct evidence.
"""

from __future__ import annotations

import re

NAMES = {
    "east": ("東の受付", "東窓口", "東の窓口"),
    "west": ("西の受付", "西窓口", "西の窓口"),
    "open": ("開いてる", "開いている"),
    "near": ("近い",),
}


def mentions(quote, subject):
    labels = NAMES.get(subject, ())
    return any(s in quote for s in labels) or bool(
        re.search(r"(?<![A-Za-z0-9_.-])" + re.escape(subject) + r"(?![A-Za-z0-9_.-])", quote)
    )


def assignment(row, source):
    """Recognize only a single complete ID=subject declaration, never a citation."""
    item = row["link"]
    raw = source.strip().removesuffix("。").strip()
    if raw != item["quote"].strip().removesuffix("。").strip():
        return False
    subject = row["key"]["subject"]
    options = (subject, *NAMES.get(subject, ()))
    return any(re.fullmatch(re.escape(row["id"]) + r"[ \t]*[=＝][ \t]*" + re.escape(x), raw) for x in options)


def annotate(rows, sources):
    groups = {}
    for row in rows:
        if row["act"] in {"ask", "quote", "withdraw", "replace"}:
            continue
        groups.setdefault(row["quote"].strip(), set()).add(row["key"]["subject"])
    for row in rows:
        index = row["key"]["subject"]
        phrase = row["quote"]
        appears = mentions(phrase, index)
        alternatives = groups.get(phrase.strip(), set()) - {index}
        info = {"by": "unknown", "basis": "declared", "surface": appears}
        problems = []
        if any(row["key"][key] in {"unknown", "unspecified"} for key in ("subject", "slot", "scope", "time")):
            problems.append("missing_scope")
        if "link" in row:
            item = row["link"]
            info.update(by=item["by"], basis=item["basis"])
            if item["basis"] != "stated":
                problems.append("subject_link_provisional")
            elif not assignment(row, sources[item["source"]]):
                problems.append("subject_link_not_stated")
            elif item["by"] != row["actor"] or item["by"] == "unknown":
                problems.append("subject_link_other_actor")
        elif alternatives and not appears:
            problems.append("same_words_different_subject")
        if index in {"east", "west"}:
            opposite = "west" if index == "east" else "east"
            if mentions(phrase, opposite):
                problems.append("subject_surface_mismatch")
            elif not appears and "link" not in row and row["act"] not in {"withdraw", "replace", "ask", "quote"}:
                problems.append("subject_missing_from_source")
        # An occurrence does not say who assigned the identifier.
        row["subject_evidence"] = info
        row["linkProblems"] = problems
        row["linkClear"] = not problems
