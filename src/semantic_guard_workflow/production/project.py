"""Build finite, scoped inputs. No network or filesystem lookups from document contents."""

from __future__ import annotations

from .engine import sha
from .references import links
from .validation import require


def distinct(values):
    return list(dict.fromkeys(values))


def graph(data):
    entries = {s["id"]: s for s in data.get("sources", [])}
    claims = data.get("claims", [])
    edges = [[k, p] for k, s in entries.items() for p in s["parents"] or []]
    d = data.get("dependencies", {})
    inputs = [d[k] for k in ("declared_by", "observed_by") if k in d]
    names = distinct(
        [
            *entries,
            *inputs,
            *(p for _, p in edges),
            *(name for c in claims for name in [c["source"], *c["checks"]]),
        ]
    )
    require(
        len(names) <= 128 and len(edges) <= 256 and sum(len(c["checks"]) for c in claims) <= 128,
        "split source register",
    )
    roots = [k for k in names if entries.get(k, {}).get("parents") == []]
    unknown = [k for k in names if entries.get(k, {}).get("parents") is None]
    # Explicit fact roles and IDs are returned. Raw text and hashes of individual documents are not.
    identifiers = [{k: c[k] for k in ("id", "source", "checks")} for c in claims]
    return {"ids": names, "parents": edges, "roots": roots, "unknown": unknown, "claims": identifiers}


def uses(data):
    given = data.get("dependencies", {})
    starts = given.get("changed", [])
    declared = list(dict.fromkeys(map(tuple, given.get("uses", []))))
    observed = list(dict.fromkeys(map(tuple, given.get("observed", []))))
    output = given.get("outputs", [])
    probes = []
    uncertain = []
    for probe in given.get("probes", []):
        if probe["before"] != probe["after"]:
            pair = (probe["source"], probe["target"])
            (probes if probe["isolated"] else uncertain).append(pair)
    docs = given.get("documents", [])
    keys = {*starts, *output, *(c["id"] for c in data.get("claims", [])), *(r["id"] for r in docs)}
    keys.update(v for e in declared + observed + probes + uncertain for v in e)
    refs = [link for d in docs for link in links(d["id"], d["text"], keys)]
    require(len(refs) <= 256, "split document set")
    # A link warrants checking the consumer. It does not prove causal dependence.
    candidates = distinct(probes + [(r["source"], r["target"]) for r in refs])
    dests = distinct(
        [*output, *(v for _, v in declared + observed + probes + uncertain), *(r["id"] for r in docs)]
    )
    unlisted = [n for n in dests if n not in output]
    require(len(dests) <= 192 and len(keys) <= 256 and len(candidates) <= 256, "split consumers")
    details = {
        "unlisted": unlisted,
        "links": refs,
        "probes": probes,
        "cochange": uncertain,
        "coverage": ("unprovided" if not given else "bounded" if given.get("complete") else "incomplete"),
    }
    return {
        "changed": starts,
        "outputs": dests,
        "declared": declared,
        "observed": observed,
        "probes": candidates,
    }, details


def indices(data):
    """Same observation, measurement procedure and identical bytes are distinct reasons for doubt."""
    maps = {k: {} for k in ("origin", "method", "content")}
    for row in data.get("sources", []):
        name = row["id"]
        for k in ("origin", "method"):
            if k in row:
                maps[k][name] = row[k]
        if "text" in row:
            maps["content"][name] = sha(row["text"].encode())
        elif "sha256" in row:
            maps["content"][name] = row["sha256"]
    return maps


def matches(maps, left, right):
    hits = {}
    for key, table in maps.items():
        # One concrete witness pair per reason is enough. Keep node identity, never the underlying text.
        candidates = {table[n]: n for n in reversed(right) if n in table}
        for n in left:
            if n in table and table[n] in candidates and candidates[table[n]] != n:
                hits[key] = [n, candidates[table[n]]]
                break
    return hits
