"""Bounded Boolean trees for the optional production-chain comparison.

The vocabulary and the choice of scope are caller inputs. A comparison is
about those predicates only. It does not establish physical realizability.
"""

from __future__ import annotations

from itertools import product

from .production_contract import _formula as validate_wire_formula


class Hold(ValueError):
    """The caller should retain the uncompiled source for review."""


def require(condition, message: str) -> None:
    if not condition:
        raise Hold(message)


def _size(n):
    require(type(n) is int and 1 <= n <= 10, "expected 1..10 fields")


def _vocabulary(fields):
    require(isinstance(fields, (list, tuple)), "field list")
    _size(len(fields))
    require(
        all(isinstance(f, str) and f.strip() for f in fields) and len(set(fields)) == len(fields),
        "invalid or duplicate field",
    )
    return {name: index for index, name in enumerate(fields, 1)}


def words(n):
    _size(n)
    return ["".join(bits) for bits in product("01", repeat=n)]


def validate(formula, n):
    _size(n)
    try:
        validate_wire_formula(formula, "formula", n)
    except ValueError as exc:
        raise Hold(str(exc)) from exc


def _holds(formula, word):
    return any(all((word[abs(k) - 1] == "1") == (k > 0) for k in term) for term in formula)


def holds(formula, word):
    require(isinstance(word, str) and set(word) <= {"0", "1"}, "invalid assignment")
    validate(formula, len(word))
    return _holds(formula, word)


def _check(tree, vocabulary, depth=0, budget=1024):
    require(depth <= 20 and budget > 0, "expression depth or node limit")
    budget -= 1
    if isinstance(tree, str):
        require(tree in vocabulary, "unknown atom")
        return budget
    require(isinstance(tree, list) and 2 <= len(tree) <= budget + 1, "invalid or oversized expression")
    op = tree[0]
    require(op in ("and", "or", "not", "if"), "unknown operator")
    require((op != "not" or len(tree) == 2) and (op != "if" or len(tree) == 3), "invalid arity")
    for child in tree[1:]:
        budget = _check(child, vocabulary, depth + 1, budget)
    return budget


def eval_ast(tree, bits):
    """Evaluate a validated expression without interpreting its DNF."""
    if isinstance(tree, str):
        return bits[tree]
    op = tree[0]
    if op == "and":
        return all(eval_ast(a, bits) for a in tree[1:])
    if op == "or":
        return any(eval_ast(a, bits) for a in tree[1:])
    if op == "not":
        return not eval_ast(tree[1], bits)
    if op == "if":
        return not eval_ast(tree[1], bits) or eval_ast(tree[2], bits)
    raise Hold("unknown operator")


def _reduce(terms):
    # With shortest terms first, later terms can never subsume earlier ones.
    unique = {t for t in terms if not any(-k in t for k in t)}
    kept = []
    for t in sorted(unique, key=lambda term: (len(term), sorted(term))):
        if not any(short <= t for short in kept):
            kept.append(t)
            require(len(kept) <= 128, "DNF exceeds the clause limit")
    return kept


def dnf(tree, fields):
    """Compile to signed, one-based terms, checking every valuation.

    None and malformed trees are not formulas. The wire encodings [] (false)
    and [[]] (true) are both legal and are distinct from an unwritten stage.
    """
    vocabulary = _vocabulary(fields)
    _check(tree, vocabulary)
    remaining = 100_000

    def compile_terms(node, negate=False):
        nonlocal remaining
        if isinstance(node, str):
            index = vocabulary[node]
            return [frozenset({-index if negate else index})]
        op, *children = node
        if op == "not":
            return compile_terms(children[0], not negate)
        if op == "if":
            op, children = "or", [["not", children[0]], children[1]]
        conjunction = (op == "and") != negate
        result = [frozenset()] if conjunction else []
        for child in children:
            other = compile_terms(child, negate)
            remaining -= len(result) * len(other) if conjunction else len(result) + len(other)
            require(remaining >= 0, "expansion budget exceeded")
            result = _reduce((a | b for a in result for b in other) if conjunction else result + other)
        return result

    compiled = [sorted(term, key=abs) for term in compile_terms(tree)]
    validate(compiled, len(fields))
    for word in words(len(fields)):
        bits = {k: b == "1" for k, b in zip(fields, word, strict=True)}
        require(eval_ast(tree, bits) == _holds(compiled, word), "tree and generated formula disagree")
    return compiled


def summarize(rule):
    """Compare written stages in both directions. Preserve missing stages."""
    _vocabulary(rule["fields"])
    n = len(rule["fields"])
    table = words(n)
    result = {}
    for stage in ("request", "spec"):
        require(stage in rule, "missing stage key")
        value = rule[stage]
        if value is not None:
            validate(value, n)
        result[stage] = None if value is None else [w for w in table if _holds(value, w)]
    request, spec = result["request"], result["spec"]
    comparable = request is not None and spec is not None
    result["weak-spec"] = sorted(set(spec) - set(request)) if comparable else None
    result["lost-at-spec"] = sorted(set(request) - set(spec)) if comparable else None
    return result


def decode(fields, word):
    """A false atom is a truth value, not necessarily an omitted requirement."""
    _vocabulary(fields)
    require(
        isinstance(word, str) and len(word) == len(fields) and set(word) <= {"0", "1"},
        "assignment does not match vocabulary",
    )
    return {name: bit == "1" for name, bit in zip(fields, word, strict=True)}
