"""A bounded review of correlations, dependency evidence and condition changes."""

from __future__ import annotations

from . import engine
from .project import distinct, graph, indices, matches, uses
from .routing import AXES, evidence_cues, route
from .validation import Invalid, canonical, require, validate

SCHEMA = "production-result/v1"
HEADER = {"schema_version": SCHEMA, "human_decision": "pending", "external_effects": False}
# A check exposes questions and evidence. It does not decide whether a person can act.
REASONS = {
    "common_origin": "同じ情報源に行き着く。元とは別の観測に照らす。",
    "checks_share": "確認資料同士が同じ観測に由来。別々に確かめた回数として数えない。",
    "common_observation": "同じ観測番号を使用。元の観測が別にあるか確かめる。",
    "method_unchecked": "出所は別と記載されているが、読み方や測り方が共通かは未確認。確認手順を照らす。",
    "dependent_inventory": "作業表と使用形跡の取得元が同じ。実物か別の作業履歴と照らす。",
    "common_method": "読み取りや測定の方法が共通。別の手順で確かめる。",
    "matching_content": "別の資料で内容の指紋が一致。単なる複製かを確かめる。",
    "origin_unknown": "由来が途切れている。原資料、転記元、循環を調べる。",
    "no_check": "別の確認資料が挙がっていない。原資料か別の観測を探す。",
    "reading_gap": "読み取った条件の差と原文の差が合わない。該当する値と条件を読み直す。",
    "unmapped_basis": "出所をたどる情報がない。対象の記載に限って出所を確認する。",
    "missing_use": "利用の記録が作業表にない。直接の参照と後続を照らす。",
    "unlisted_output": "一覧外の利用先がある。対象に含めるか確認する。",
    "reference_only": "記載に参照先がある。実際の利用か単なる案内かを確かめる。",
    "unexpected_change": "一つの前提を変えると経路外の出力が変化。途中の依存を探す。",
    "cochange": "同時に別の要因も変化。一つずつ条件を変えて確認する。",
    "coverage_gap": "調べた範囲が不明または途中。未観測の行先を独立と決めず、残りを照らす。",
    "no_consumer": "変更した前提の使い先がない。未使用と転記漏れを見分ける。",
    "condition_gap": "仕様・設計・見本と要求の間に差がある。該当する反例を確認する。",
    "choice_loss": "前段で可能だった出力を除いている。選択権と理由を確認する。",
    "pending_observation": "未確認の欄で結論が変わり得る。対照例の異なる欄を調べる。",
    "premise_gap": "作業が参照した前提と、別に確認した前提を突き合わせる。",
    "conflict": "前提が矛盾する。影響する工程を留め、該当する原文とともに訂正を求める。",
    "unconfirmed": "前提が未確認。どこまで読めたかと前提の記載を確かめる。",
}


def error(code: str, field: str = "") -> dict:
    return {
        **HEADER,
        "status": "error",
        "error": {
            "code": code,
            "field": field,
            "hint": "Check production-check/v1 and the pinned local Lean build.",
        },
    }


def review_origins(data, facts, traces, add):
    registry = {r["id"]: r for r in data.get("sources", [])}
    table = {r["id"]: r for r in traces}
    maps = indices(data)
    for spec, item in zip(data.get("claims", []), facts, strict=True):
        key = item["id"]
        primary = table[item["source"]]
        item.update(
            speaker=spec.get("speaker", "unknown"),
            reader=spec.get("reader", "unknown"),
            purpose=spec.get("purpose", "fact"),
        )
        item["source_actor"] = registry.get(primary["id"], {}).get("actor", "unknown")
        if not primary["complete"]:
            add("origin_unknown", key, [primary["id"], *primary["unknown"], *primary["cycles"]])
        if not item["checks"] and item["purpose"] == "fact":
            add("no_check", key, [primary["id"]])
        alternatives = []
        unchecked = []
        for pair in item["checks"]:
            other = table[pair["id"]]
            evidence = [primary["id"], other["id"]]
            if pair["shared_nodes"]:
                add("common_origin", key, evidence + pair["roots"] + pair["shared_nodes"])
            if not other["complete"]:
                add("origin_unknown", key, [other["id"], *other["unknown"], *other["cycles"]])
            links = matches(maps, primary["nodes"], other["nodes"])
            pair["additional_matches"] = links
            for criterion, ids in links.items():
                code = {
                    "content": "matching_content",
                    "method": "common_method",
                    "origin": "common_observation",
                }[criterion]
                add(code, key, evidence + ids)
            # Even separate registered roots can share errors. Do not call this verification.
            if pair["relation"] == "disjoint" and not pair["shared_nodes"] and not links:
                alternatives.append(other["id"])
                if not maps["method"].get(primary["id"]) or not maps["method"].get(other["id"]):
                    unchecked.append(other["id"])
        if item["purpose"] == "fact" and unchecked:
            add("method_unchecked", key, [primary["id"], *unchecked])
        # Two further reports copied from the same original are only one line of evidence.
        for pos, a in enumerate(alternatives):
            for b in alternatives[pos + 1 :]:
                left, right = table[a]["nodes"], table[b]["nodes"]
                common = sorted(set(left) & set(right))
                links = matches(maps, left, right)
                if common or links:
                    add("checks_share", key, [a, b, *common, *(n for pair in links.values() for n in pair)])
                    break
        item["separate_as_recorded"] = alternatives


def review_usage(data, usage, details, origins, add):
    deps = data.get("dependencies")
    if not deps:
        return
    for key in details["unlisted"]:
        add("unlisted_output", key, [key])
    for source, target in usage["missing"]:
        add("missing_use", target, [source, target])
    for source, target in usage["probe_only"]:
        if (source, target) in details["probes"]:
            add("unexpected_change", target, [source, target])
        if any(r["source"] == source and r["target"] == target for r in details["links"]):
            add("reference_only", target, [source, target])
    for source, target in details["cochange"]:
        add("cochange", target, [source, target])
    routes = {r["from"]: r["to"] for r in usage["routes"]}
    for key in deps["changed"]:
        if not any(n != key for n in routes[key]):
            add("no_consumer", key, [key])
    left, right = deps.get("declared_by"), deps.get("observed_by")
    if left and right:
        table = {r["id"]: r for r in origins}
        x, y = table[left], table[right]
        common = sorted(set(x["nodes"]) & set(y["nodes"]))
        overlap = matches(indices(data), x["nodes"], y["nodes"])
        details["comparison"] = {
            "declared_by": left,
            "observed_by": right,
            "shared": common,
            "matches": overlap,
        }
        if common or overlap:
            add(
                "dependent_inventory",
                data["artifact"],
                [left, right, *common, *(n for v in overlap.values() for n in v)],
                affected=usage["review"],
            )
            details["coverage"] = "same_source" if common else "association"
        elif not x["complete"] or not y["complete"]:
            add("coverage_gap", data["artifact"], [left, right], affected=usage["review"])
            details["coverage"] = "unknown_origin"
    elif left or right:
        add("coverage_gap", data["artifact"], [left or right], affected=usage["review"])
        details["coverage"] = "unknown_origin"
    if details["coverage"] == "incomplete":
        add("coverage_gap", data["artifact"], deps["changed"], affected=usage["review"])


def review_chain(chain, add):
    if not chain:
        return
    for r in chain["rules"]:
        if r["issues"] or r.get("design-vs-request"):
            add("condition_gap", r["name"], r["issues"] or ["design-vs-request"])
        lost = [f for f in ("lost-at-spec", "lost-at-design", "lost-vs-request") if r.get(f)]
        if lost:
            add("choice_loss", r["name"], lost)
        for k, reading in (r.get("observed") or {}).items():
            if reading and reading["state"] == "unconfirmed":
                add("pending_observation", r["name"], [k, *[str(p["field"]) for p in reading["depends"]]])
    for flow in chain["flow"]:
        if flow.get("unused"):
            add("no_consumer", flow["name"], flow["unused"])
        for i, x in enumerate(flow["jobs"]):
            name = x.get("name", str(i))
            if x["invalid"] or x.get("review"):
                evidence = [name, *x.get("review", []), *x.get("missing", []), *x.get("extra", [])]
                evidence.extend(str(k) for pair in x["invalid"] for k in pair)
                add("premise_gap", flow["name"], evidence, affected=[name])
            if x["value"] in ("conflict", "unconfirmed", "missing"):
                add(
                    "conflict" if x["value"] == "conflict" else "unconfirmed",
                    flow["name"],
                    [name, *map(str, x["reasons"])],
                    affected=[name],
                )


def check(data):
    locations = validate(data)
    # Bind the receipt to the full input. Limit only the wording cues to the named occurrence.
    selected = {**data, **{k: data[k][span["start"] : span["end"]] for k, span in locations.items()}}
    context, phase = data["context"], data["phase"]
    signals = tuple(data.get("signals", []))
    structured = bool(data.get("claims") or data.get("dependencies") or data.get("chain"))
    trigger = route(
        context,
        phase,
        selected.get("before", ""),
        selected.get("after", ""),
        signals=signals,
        structured=structured,
        reading=data.get("reading"),
    )
    if locations:
        trigger["focus"] = locations
    if not trigger["run"]:
        return {
            **HEADER,
            "status": "ok",
            "state": "skipped",
            "trigger": trigger,
            "engine": "none",
            "findings": [],
            "handoff": None,
        }
    details = {}
    if structured or "reading" in data:
        network, details = uses(data)
        fields = data.get("reading")
        axes = (
            [
                {"axis": key, "before": fields["before"].get(key, []), "after": fields["after"].get(key, [])}
                for key in AXES
            ]
            if fields
            else []
        )
        query = {**graph(data), **network, "chain": data.get("chain"), "reading": axes}
        analysis, mode, rev = engine.run(query)
        if analysis["changed_axes"] != trigger.get("changed_axes", []):
            raise engine.Unavailable
    else:
        analysis = {"claims": [], "origins": [], "usage": {}, "chain": None, "changed_axes": []}
        mode, rev = "none", None
    usage = analysis["usage"]
    routes = {r["from"]: r["to"] for r in usage.get("routes", [])}
    issues = []

    anchors = [f"@{key}[{loc['start']}:{loc['end']}]" for key, loc in locations.items()]

    def add(code, subject, evidence, affected=None):
        item = {
            "code": code,
            "subject": subject,
            "evidence": distinct([*evidence, *anchors]),
            "review": distinct(routes.get(subject, []) if affected is None else affected),
        }
        if item not in issues:
            issues.append(item)

    review_origins(data, analysis["claims"], analysis["origins"], add)
    review_usage(data, usage, details, analysis["origins"], add)
    review_chain(analysis["chain"], add)
    literal, basis = evidence_cues(selected, trigger)
    signals = set(signals) | set(trigger["reasons"]) | literal
    if "reading_gap" in signals:
        add("reading_gap", data["artifact"], ["before", "after"])
    if "changed_use" in signals:
        signals.add("consumer")
    if trigger.get("unresolved"):
        signals.add("uncertain")
    mapped = data.get("claims", [])
    if trigger.get("reading_purpose") == "fact":
        mapped = [c for c in mapped if c.get("purpose", "fact") == "fact"]
    if not mapped and (
        basis or signals.intersection({"source", "premise", "quantity", "uncertain", "conflict"})
    ):
        add("unmapped_basis", data["artifact"], ["sources", *basis])
    if not data.get("dependencies") and (signals.intersection({"consumer", "premise"}) or phase == "reuse"):
        add("coverage_gap", data["artifact"], ["dependencies"])
    if "conflict" in signals:
        add("conflict", data["artifact"], ["stated_conflict"], affected=usage.get("review", []))
    if "uncertain" in signals:
        add("unconfirmed", data["artifact"], ["open" if trigger.get("unresolved") else "text"])
    require(len(issues) <= 512, "split observations")
    if "dependencies" in data:
        usage.update(details)
        if details["coverage"] != "bounded":
            usage["not_cleared"] = usage["outside"]
    observation = engine.sha(canonical(data))
    roles = {
        c["id"]: {k: c[k] for k in ("speaker", "reader", "purpose", "source_actor")}
        for c in analysis["claims"]
    }
    for item in issues:
        item["attribution"] = (
            roles.get(item["subject"])
            if item["code"]
            in {
                "common_origin",
                "common_method",
                "method_unchecked",
                "checks_share",
                "common_observation",
                "matching_content",
                "no_check",
                "origin_unknown",
            }
            else None
        )
        if item["code"] in ("unmapped_basis", "reading_gap") and "reading_purpose" in trigger:
            item["attribution"] = {
                "purpose": trigger["reading_purpose"],
                "reader": trigger["read_by"],
                "speaker": "unknown",
                "source_actor": "unknown",
            }
    handoff = {
        "schema_version": "production-observation/v1",
        "artifact": data["artifact"],
        "revision": data["revision"],
        "phase": phase,
        "input_sha256": observation,
        "read_by": trigger.get("read_by", "unknown"),
        "program_sha256": rev,
        "human_decision": "pending",
        "items": issues,
    }
    handoff["sha256"] = engine.sha(canonical(handoff))
    return {
        **HEADER,
        "status": "ok",
        "trigger": trigger,
        "engine": mode,
        "program_sha256": rev,
        "state": "needs_input" if mode == "none" else ("review" if issues else "checked"),
        "input_sha256": observation,
        "artifact": data["artifact"],
        "revision": data["revision"],
        "findings": [dict(item, next_action=REASONS[item["code"]]) for item in issues],
        "analysis": analysis,
        "handoff": handoff,
        "truth_checked": False,
        "complete_inventory_proven": False,
    }


def audit_production(payload):
    try:
        return check(payload)
    except Invalid as ex:
        return error("invalid_input", str(ex))
    except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
        return error("invalid_input")
    except (OSError, engine.Unavailable):
        return error("engine_unavailable")


def for_artifact(production, artifact_id, text, *, withheld):
    """Bind a selected check to the exact item being handed off."""
    if withheld:
        return error("withheld_context")
    if (
        type(production) is not dict
        or not artifact_id
        or production.get("artifact", artifact_id) != artifact_id
        or production.get("after", text) != text
        or production.get("context", "production") != "production"
    ):
        return error("artifact_mismatch")
    return audit_production(
        {
            "schema_version": "production-check/v1",
            "phase": "handoff",
            **production,
            "context": "production",
            "artifact": artifact_id,
            "after": text,
        }
    )
