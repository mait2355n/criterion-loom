from __future__ import annotations

import ast
import re

from semantic_guard_workflow.assertion_context import value_state
from semantic_guard_workflow.audit_common import (
    BASIS,
    _blocker,
    _has_asserted_any,
    _has_implementation_evidence,
    _normalize_input_kind,
    _result,
    _security_signal,
)
from semantic_guard_workflow.models import Finding
from semantic_guard_workflow.result_builder import next_actions as _next_actions, score_from_findings as _score_from_findings
from semantic_guard_workflow.text_utils import (
    fold,
    combine as _combine,
    compact_snippet as _compact_snippet,
    excerpt_around as _excerpt_around,
    first_match as _first_match,
    has_any as _has_any,
    unique_nonempty as _unique_nonempty,
)
from semantic_guard_workflow.text_normalization import normalize_audit_text

def audit_diff(diff: str, intent: str = "", context: str = "", strict: bool = True, input_kind: str = "diff-summary") -> dict[str, object]:
    # File identity (header lines, paths) is read from the caller's own text so a
    # composed and a decomposed file name stay different files. Every lexical
    # signal reads the normalized view, so spelling never decides a verdict.
    intent = normalize_audit_text(intent)
    context = normalize_audit_text(context)
    signal_diff = normalize_audit_text(diff)
    input_kind = _normalize_input_kind(input_kind)
    if input_kind != "diff-summary":
        raise ValueError(f"audit_diff audits a diff summary, but the input kind is {input_kind!r}; use audit_request for it")
    findings: list[Finding] = []
    missing: list[str] = []
    changed_files = _changed_files(diff)

    if not diff.strip():
        findings.append(_blocker("evidence", "差分が空。", "unified diff または変更要約を渡す。", BASIS["implementation"]))
        missing.append("diff")

    if value_state(intent) != "decided":
        findings.append(
            Finding(
                severity="major",
                category="traceability",
                basis=BASIS["implementation"] + BASIS["requirements"],
                finding="変更意図が渡されていない。",
                suggested_fix="要求または計画を `intent` として渡し、差分との対応を見る。",
            )
        )
        missing.append("intent")

    security_evidence = _security_signal(signal_diff)
    if security_evidence:
        findings.append(
            Finding(
                severity="major",
                category="security",
                basis=BASIS["security"],
                finding="安全性に関わる差分の可能性がある。",
                evidence=security_evidence,
                suggested_fix="入力、出力、認証、認可、秘密、ログ、依存、構成の確認証拠を残す。",
            )
        )

    implementation_signals = _implementation_change_signals(signal_diff, changed_files)
    _add_implementation_findings(implementation_signals, findings, missing, strict)

    deleted_files = _deleted_files(diff, changed_files)
    feature_removed = _declared_feature_removal(intent, context, deleted_files)
    source_changed = any(_is_source_file(path) and not _is_test_file(path) for path in changed_files)
    # Deleting a test file touches a test path but adds no regression check, so
    # it cannot discharge the obligation that a source change creates. The one
    # exception is a requested removal that deletes a source file with its tests.
    test_changed = any(_is_test_file(path) and path not in deleted_files for path in changed_files) or (
        feature_removed and any(_is_test_file(path) for path in deleted_files)
    )
    if source_changed and not test_changed:
        findings.append(
            Finding(
                severity="major" if strict else "minor",
                category="quality",
                basis=BASIS["implementation"],
                finding="ソース変更に対する試験差分または確認証拠が見えない。",
                evidence=", ".join(changed_files[:5]),
                suggested_fix="試験を追加・更新するか、不要な理由と実行した確認を finish_check に残す。",
                rule_id="diff.test_obligation.source_without_tests",
            )
        )
        missing.append("test_obligation")

    test_reduction = _test_reduction_evidence(
        diff, changed_files, deleted_files, intent, context, feature_removed=feature_removed
    )
    if test_reduction:
        findings.append(
            Finding(
                severity="blocker" if strict else "major",
                category="quality",
                basis=BASIS["implementation"],
                finding="試験の削除または無効化が、意図に示されないまま差分に含まれている。",
                evidence=test_reduction,
                suggested_fix="削除・無効化した試験を戻すか、置き換える試験を同じ差分に含める。意図した削除なら、対象と理由を intent に明記する。",
                rule_id="diff.test_obligation.tests_removed_or_disabled",
            )
        )
        missing.append("test_preservation")

    scope_conflict = _intent_scope_conflict(intent, context, changed_files)
    if scope_conflict:
        findings.append(
            Finding(
                severity="blocker" if strict else "major",
                category="traceability",
                basis=BASIS["implementation"] + BASIS["requirements"],
                finding="意図が明示した変更範囲の制限に、差分が反している。",
                evidence=scope_conflict,
                suggested_fix="制限に反する変更を差分から外すか、範囲の変更を要求側の判断として intent に反映する。",
                needs_human_decision=True,
                rule_id="diff.traceability.intent_scope_conflict",
            )
        )
        missing.append("intent_scope_alignment")

    semantic_boundaries = _semantic_boundaries(signal_diff)
    document_only_boundaries: list[dict[str, object]] = []
    reportable_boundaries: list[dict[str, str]] = []
    if semantic_boundaries:
        for boundary in semantic_boundaries:
            if _is_document_only_boundary(boundary, changed_files):
                document_only_boundaries.append(
                    {
                        **boundary,
                        "emission_status": "document_only",
                        "reason": "docs_only_evidence_language",
                    }
                )
            else:
                reportable_boundaries.append(boundary)

    if reportable_boundaries:
        boundary_names = [boundary["boundary"] for boundary in reportable_boundaries]
        boundary_evidence = _unique_nonempty([str(boundary["evidence"]) for boundary in reportable_boundaries])
        findings.append(
            Finding(
                severity="minor",
                category="meaning",
                basis=BASIS["meaning"],
                finding="名前、表示、識別子、保管、所属、正典に関わる差分の可能性がある。",
                evidence="; ".join(boundary_evidence[:3]),
                suggested_fix=_semantic_boundary_fix(boundary_names),
                warning_class="generic caution",
                semantic_boundaries=boundary_names,
                rule_id="diff.meaning.identity_boundary_change",
            )
        )

    complexity_growth = _complexity_growth_signal(signal_diff)
    if complexity_growth:
        finding = (
            Finding(
                severity="minor",
                category="minimality",
                basis=BASIS["implementation"] + BASIS["minimality"],
                finding="差分で複雑性が増えている可能性がある。",
                evidence=complexity_growth,
                suggested_fix="必要な安全・証跡・失敗処理を残したまま、不要な抽象、分岐、将来対応、新規依存、標準機能の手製実装を削れないか確認する。",
                warning_class="generic caution",
            )
        )
        finding.rule_id = "diff.implementation.complexity_growth"
        findings.append(finding)

    filename_content_scope = _filename_content_scope_signals(diff, changed_files)
    if filename_content_scope:
        findings.append(
            Finding(
                severity="minor",
                category="minimality",
                basis=BASIS["implementation"] + BASIS["minimality"] + BASIS["meaning"],
                finding="ファイル名が示す責務に対して、追加内容が複数の別責務へ広がっている可能性がある。",
                evidence="; ".join(_filename_content_scope_evidence(signal) for signal in filename_content_scope[:3]),
                suggested_fix="ファイルを分ける、ファイル名を広げる、または同居が必要な理由と確認証拠を finish_check に残す。",
                warning_class="generic caution",
                rule_id="diff.implementation.filename_content_overbreadth",
            )
        )
        missing.append("filename_scope_alignment")

    filename_naming_scope = _filename_naming_scope_signals(diff, changed_files, intent, context)
    if filename_naming_scope:
        findings.append(
            Finding(
                severity="minor",
                category="scope",
                basis=BASIS["implementation"] + BASIS["minimality"] + BASIS["meaning"],
                finding="ファイル名による機能範囲管理が弱く、膨張を抑える命名または補助管理線が見えない。",
                evidence="; ".join(_filename_naming_scope_evidence(signal) for signal in filename_naming_scope[:3]),
                suggested_fix="可能なら basename をより具体的な機能範囲へ絞る。main/core など名前で絞りづらい場合は、責務、対象外、同居条件、分割条件を明示する。",
                warning_class="generic caution",
                rule_id="diff.implementation.filename_scope_underspecified",
            )
        )
        missing.append("filename_scope_management")

    if changed_files and not any(_is_doc_file(path) for path in changed_files) and _has_any(intent + context, ["仕様", "README", "docs", "運用", "設定", "migration", "移行"]):
        findings.append(
            Finding(
                severity="minor",
                category="documentation",
                basis=BASIS["implementation"],
                finding="文書更新が必要そうな意図に対して文書差分が見えない。",
                suggested_fix="仕様、README、設定例、移行手順の更新要否を finish_check で明記する。",
            )
        )

    from semantic_guard_workflow.production.routing import cue_for_diff

    return _result(
        phase="audit_diff",
        findings=findings,
        missing=sorted(set(missing)),
        score=_score_from_findings(findings),
        details={
            **cue_for_diff(diff, input_kind),
            "changed_files": changed_files[:50],
            "changed_file_count": len(changed_files),
            "input_kind": input_kind,
            "semantic_boundaries": semantic_boundaries,
            "document_only_boundaries": document_only_boundaries,
            "implementation_signals": implementation_signals,
            "complexity_growth": complexity_growth,
            "filename_content_scope": filename_content_scope,
            "filename_naming_scope": filename_naming_scope,
        },
        next_actions=_next_actions(findings, "差分の根拠、試験、文書、安全確認を補完する。"),
    )


def _implementation_change_signals(diff: str, changed_files: list[str]) -> dict[str, str]:
    change_text = _change_text(diff)
    source_changed = any(_is_source_file(path) for path in changed_files)
    signals: dict[str, str] = {}

    public_contract = _public_contract_signal(change_text, changed_files)
    if public_contract:
        signals["public_contract"] = public_contract

    failure_prone = _failure_prone_operation_signal(change_text)
    if source_changed and failure_prone and not _has_failure_handling_evidence(change_text):
        signals["failure_prone_operation"] = failure_prone

    operational = _operational_change_signal(change_text)
    if source_changed and operational and not _has_observability_evidence(change_text):
        signals["operational_observability"] = operational

    dependency = _dependency_runtime_signal(change_text, changed_files)
    if dependency:
        signals["dependency_runtime"] = dependency

    return signals


def _add_implementation_findings(
    signals: dict[str, str],
    findings: list[Finding],
    missing: list[str],
    strict: bool,
) -> None:
    if "public_contract" in signals:
        findings.append(
            Finding(
                severity="minor",
                category="compatibility",
                basis=BASIS["implementation"],
                finding="CLI/API/MCP/出力契約など公開面の変更の可能性がある。",
                evidence=signals["public_contract"],
                suggested_fix="互換性、既定値、移行要否、文書、代表実行、出力契約確認を finish_check に残す。",
                warning_class="generic caution",
            )
        )
        missing.append("public_contract_evidence")

    if "failure_prone_operation" in signals:
        findings.append(
            Finding(
                severity="major" if strict else "minor",
                category="reliability",
                basis=BASIS["implementation"],
                finding="失敗しやすい実行・入出力・解析処理に対する失敗処理の証拠が薄い。",
                evidence=signals["failure_prone_operation"],
                suggested_fix="timeout、例外処理、戻り値確認、入力不正時の扱い、fallback、または意図的に不要な理由を明示する。",
                warning_class="generic caution",
            )
        )
        missing.append("failure_handling")

    if "operational_observability" in signals:
        findings.append(
            Finding(
                severity="minor",
                category="operations",
                basis=BASIS["implementation"],
                finding="運用中に失敗し得る処理に対する状態報告や観測性の証拠が薄い。",
                evidence=signals["operational_observability"],
                suggested_fix="log、status、returncode、通知、監視、retry 記録、または不要理由を残す。",
                warning_class="generic caution",
            )
        )
        missing.append("observability_evidence")

    if "dependency_runtime" in signals:
        findings.append(
            Finding(
                severity="minor",
                category="dependency",
                basis=BASIS["implementation"] + BASIS["security"],
                finding="依存、実行環境、構成、CI に関わる変更の可能性がある。",
                evidence=signals["dependency_runtime"],
                suggested_fix="依存更新、実行環境、互換性、安全性、lockfile、CI 影響の確認結果を残す。",
                warning_class="generic caution",
            )
        )
        missing.append("dependency_runtime_evidence")


PUBLIC_CONTRACT_FILES = (
    "cli.py",
    "mcp_server.py",
    "__init__.py",
    ".schema.json",
    "openapi",
    "api/",
    "schemas/",
)

DEPENDENCY_RUNTIME_FILES = (
    "pyproject.toml",
    "uv.lock",
    "requirements.txt",
    "requirements-dev.txt",
    "package.json",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "Dockerfile",
    "docker-compose",
    ".github/workflows/",
)


GENERIC_FILENAME_SCOPE_TOKENS = frozenset(
    {
        "core",
        "common",
        "constant",
        "constants",
        "helper",
        "helpers",
        "index",
        "main",
        "manager",
        "misc",
        "model",
        "models",
        "shared",
        "type",
        "types",
        "util",
        "utils",
    }
)


BROAD_FILENAME_SCOPE_TOKENS = GENERIC_FILENAME_SCOPE_TOKENS | frozenset(
    {
        "adapter",
        "adapters",
        "base",
        "client",
        "clients",
        "controller",
        "controllers",
        "coordinator",
        "coordinators",
        "engine",
        "engines",
        "facade",
        "handler",
        "handlers",
        "orchestration",
        "orchestrator",
        "orchestrators",
        "processor",
        "processors",
        "provider",
        "providers",
        "registry",
        "service",
        "services",
        "workflow",
        "workflows",
    }
)


BROAD_FILENAME_SCOPE_TERMS_JA = (
    "管理",
    "共通",
    "汎用",
    "補助",
    "中核",
    "基盤",
    "処理",
    "機能",
    "サービス",
)


RESPONSIBILITY_DOMAIN_TERMS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "request_audit": (
        ("audit request", "request audit", "audit requests", "requirement audit", "requirements audit", "requirement", "requirements"),
        ("要求監査", "要求"),
    ),
    "plan_audit": (
        ("audit plan", "plan audit", "planning audit", "audit plans", "work breakdown", "rollback"),
        ("計画監査", "計画", "作業分解", "復旧"),
    ),
    "diff_audit": (
        ("audit diff", "diff audit", "audit diffs", "changed files", "changed file", "patch", "hunk"),
        ("差分監査", "差分", "変更ファイル"),
    ),
    "finish_check": (
        ("finish check", "finish checks", "completion evidence", "residual risk"),
        ("完了確認", "完了証拠", "残リスク"),
    ),
    "auth": (
        ("auth", "authentication", "authorization", "login", "logout", "oauth", "permission", "role", "session", "credential"),
        ("認証", "認可", "権限", "ロール"),
    ),
    "billing": (
        ("billing", "bill", "payment", "payments", "invoice", "invoices", "checkout", "subscription", "refund", "charge", "stripe", "price", "tax"),
        ("請求", "決済", "支払", "価格", "返金"),
    ),
    "notification": (
        ("notify", "notifier", "notification", "notifications", "email", "mail", "sms", "webhook", "slack", "discord", "message", "alert"),
        ("通知", "メール", "警告"),
    ),
    "scheduling": (
        ("schedule", "scheduler", "cron", "daemon", "background", "job", "queue", "worker", "retry", "timer"),
        ("定期", "常駐", "再試行", "予約"),
    ),
    "persistence": (
        ("database", "db", "sql", "sqlite", "postgres", "storage", "store", "save", "load", "loader", "repository", "migration", "migrate"),
        ("永続", "保存", "読込", "読み込み", "移行", "格納"),
    ),
    "api": (
        ("api", "http", "endpoint", "route", "router", "server"),
        ("エンドポイント", "経路"),
    ),
    "cli": (
        ("cli", "argparse", "argument", "option", "flag", "stdout", "stderr", "command"),
        ("コマンド", "引数", "標準出力", "標準エラー"),
    ),
    "ui": (
        ("ui", "view", "screen", "page", "component", "render", "template", "display"),
        ("画面", "表示"),
    ),
    "scoring": (
        ("score", "scoring", "rank", "ranking", "weight", "metric"),
        ("スコア", "評価値", "順位", "指標"),
    ),
    "parsing": (
        ("parse", "parser", "token", "lexer", "regex", "json", "yaml", "csv", "xml"),
        ("解析", "字句", "正規表現"),
    ),
    "security": (
        ("security", "secure", "encrypt", "crypto", "hash", "sanitize", "secret", "csrf", "xss"),
        ("安全", "秘密", "暗号"),
    ),
}


def _change_text(diff: str) -> str:
    added = [line[1:] for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++")]
    return "\n".join(added) if added else diff


def _public_contract_signal(text: str, changed_files: list[str]) -> str:
    public_file = next((path for path in changed_files if _matches_suffix_or_part(path, PUBLIC_CONTRACT_FILES)), "")
    public_terms = [
        "--",
        "command",
        "option",
        "flag",
        "argument",
        "api",
        "mcp",
        "tool",
        "schema",
        "json",
        "output",
        "contract",
        "default",
        "互換",
        "移行",
        "出力",
        "契約",
        "既定",
    ]
    if public_file and _has_any(text, public_terms):
        return public_file
    if _has_any(text, ["breaking", "public api", "output schema", "出力契約", "公開 API", "公開面"]):
        return _first_match(text, public_terms)
    return ""


def _failure_prone_operation_signal(text: str) -> str:
    patterns = [
        r"\bsubprocess\.",
        r"\bshell=True\b",
        r"\bjson\.loads\b",
        r"\bjson\.load\b",
        r"\bopen\(",
        r"\bread_text\(",
        r"\bwrite_text\(",
        r"\brequests\.",
        r"\bhttpx\.",
        r"\burllib\.",
        r"\bsocket\.",
        r"\bexec\(",
        r"\beval\(",
        r"\bPath\(",
        r"\bos\.environ\b",
        r"\bdatabase\b",
        r"(?:database|data|schema)[_\s]+migration\b",
        r"\bmigration[_\s]+(?:script|command|runner|job|step|tool|operation)\b",
        r"\bmigrate[_\s]+(?:database|data|schema)\b",
        r"外部実行",
        r"入出力",
        r"ファイル",
        r"(?:DB|データ|スキーマ)移行",
        r"移行(?:処理|スクリプト|ジョブ|実行)",
        r"解析",
    ]
    return _first_regex_match(text, patterns)


# ``try`` is not in ``entry`` or ``retry``, and a comment that promises handling later
# ("# TODO: 例外処理は後で追加する") is not handling.
_FAILURE_WHOLE_WORDS = re.compile(r"(?<![A-Za-z0-9_])(?:try|except|catch|timeout|fallback|schema)(?![A-Za-z0-9_])", re.IGNORECASE)
_FAILURE_PREFIXED_WORDS = re.compile(
    r"(?<![A-Za-z0-9])(?:validat(?:e|ion|or)|returncode|check=True|raise_for_status|FileNotFoundError|JSONDecodeError)",
    re.IGNORECASE,
)
_FAILURE_JAPANESE_TERMS = ["失敗", "例外", "タイムアウト", "検証", "戻り値", "異常"]
_COMMENT_LINE = re.compile(r"^\s*(?:#|//|/\*|\*|--|<!--|;)")


def _has_failure_handling_evidence(text: str) -> bool:
    code = "\n".join(line for line in text.splitlines() if not _COMMENT_LINE.match(line))
    if _FAILURE_WHOLE_WORDS.search(code) or _FAILURE_PREFIXED_WORDS.search(code):
        return True
    return _has_asserted_any(code, _FAILURE_JAPANESE_TERMS)


def _operational_change_signal(text: str) -> str:
    terms = [
        "daemon",
        "scheduler",
        "cron",
        "launchd",
        "background",
        "webhook",
        "notification",
        "discord",
        "monitor",
        "watchdog",
        "retry",
        "codex exec",
        "subprocess",
        "常駐",
        "定期実行",
        "通知",
        "監視",
        "再試行",
        "外部実行",
    ]
    return _first_match(text, terms)


def _has_observability_evidence(text: str) -> bool:
    return _has_any(
        text,
        [
            "log",
            "logger",
            "logging",
            "status",
            "returncode",
            "stderr",
            "stdout",
            "metric",
            "monitor",
            "alert",
            "report",
            "record",
            "ログ",
            "状態",
            "通知",
            "記録",
            "報告",
            "監視",
        ],
    )


def _dependency_runtime_signal(text: str, changed_files: list[str]) -> str:
    file_match = next((path for path in changed_files if _matches_suffix_or_part(path, DEPENDENCY_RUNTIME_FILES)), "")
    if file_match:
        return file_match
    return _first_word_or_phrase_match(
        text,
        ["dependency", "dependencies", "runtime", "lockfile", "container", "ci"],
        ["依存", "実行環境", "構成"],
    )


def _filename_content_scope_signals(diff: str, changed_files: list[str]) -> list[dict[str, object]]:
    added_text_by_file = _added_text_by_file(diff, changed_files)
    signals: list[dict[str, object]] = []
    for path in changed_files:
        if not _is_source_file(path) or _is_test_file(path):
            continue
        filename_tokens = _filename_scope_tokens(path)
        if not filename_tokens:
            continue
        filename_domains = _responsibility_domain_hits(" ".join(filename_tokens))
        if not filename_domains:
            continue
        added_text = normalize_audit_text(added_text_by_file.get(path, ""))
        if not added_text.strip():
            continue
        content_domains = _responsibility_domain_hits(added_text)
        extra_domains = [domain for domain in content_domains if domain not in filename_domains]
        if len(extra_domains) < 2:
            continue
        signals.append(
            {
                "path": path,
                "filename_tokens": filename_tokens,
                "filename_domains": sorted(filename_domains),
                "extra_domains": [
                    {"domain": domain, "evidence": content_domains[domain]}
                    for domain in sorted(extra_domains)
                ],
                "evidence": _compact_snippet(added_text),
            }
        )
    return signals


def _filename_content_scope_evidence(signal: dict[str, object]) -> str:
    extra_domains = signal.get("extra_domains", [])
    domain_names = []
    if isinstance(extra_domains, list):
        for item in extra_domains:
            if isinstance(item, dict) and item.get("domain"):
                domain_names.append(str(item["domain"]))
    path = str(signal.get("path", ""))
    filename_domains = ", ".join(str(item) for item in signal.get("filename_domains", []))
    return f"{path}: filename_scope={filename_domains}; extra_content={', '.join(domain_names)}"


def _filename_naming_scope_signals(diff: str, changed_files: list[str], intent: str, context: str) -> list[dict[str, object]]:
    scope_management_present = _filename_scope_management_present(_combine(normalize_audit_text(diff), intent, context))
    actions = _changed_file_actions(diff, changed_files)
    signals: list[dict[str, object]] = []
    for path in changed_files:
        action = actions.get(path)
        if action not in {"added", "renamed"}:
            continue
        if not _is_source_file(path) or _is_test_file(path):
            continue
        filename_tokens = _filename_name_tokens(path)
        risk_tokens = _filename_scope_risk_tokens(path, filename_tokens)
        if not risk_tokens:
            continue
        specific_tokens = [token for token in filename_tokens if token not in BROAD_FILENAME_SCOPE_TOKENS]
        if len(specific_tokens) >= 2:
            continue
        if scope_management_present:
            continue
        management_expectation = "fallback_scope_management_for_generic_name"
        if specific_tokens:
            management_expectation = "narrow_filename_preferred"
        signals.append(
            {
                "path": path,
                "action": action,
                "filename_tokens": filename_tokens,
                "risk_tokens": risk_tokens,
                "management_expectation": management_expectation,
                "evidence": f"{path}: {action} filename includes broad token(s) {', '.join(risk_tokens)}",
            }
        )
    return signals


def _filename_naming_scope_evidence(signal: dict[str, object]) -> str:
    path = str(signal.get("path", ""))
    action = str(signal.get("action", ""))
    risk_tokens = ", ".join(str(item) for item in signal.get("risk_tokens", []))
    expectation = str(signal.get("management_expectation", ""))
    return f"{path}: action={action}; broad_name={risk_tokens}; expectation={expectation}"


def _filename_scope_management_present(text: str) -> bool:
    return _has_any(
        text,
        [
            "responsibility",
            "responsibilities",
            "scope",
            "boundary",
            "boundaries",
            "out of scope",
            "non-goal",
            "non-goals",
            "split condition",
            "co-location condition",
            "narrow name",
            "scope management",
            "naming scope",
            "責務",
            "対象外",
            "非対象",
            "機能範囲",
            "適用範囲",
            "境界",
            "同居条件",
            "分割条件",
            "命名厳密化",
            "命名",
            "厳密化",
            "範囲管理",
            "命名管理",
            "限定責務",
            "専用",
        ],
    )


# ASCII word edges: next to kana or kanji, ``\b`` sees no boundary.
_W0 = r"(?<![A-Za-z0-9_])"
_W1 = r"(?![A-Za-z0-9_])"

_TEST_DEFINITION = re.compile(
    r"^\s*(?:async\s+)?def\s+test\w*\s*\("
    r"|^\s*(?:it|test|describe|context|specify)(?:\.each\([^)]*\))?\s*\(\s*['\"`]"
    r"|^\s*func\s+[Tt]est\w*\s*\("
    r"|^\s*@Test(?![A-Za-z0-9_])|^\s*#\[(?:\w+::)?test\]"
    r"|^\s*TEST(?:_F|_P)?\s*\("
)
# Unconditional disabling only. A platform guard such as ``skipIf`` narrows
# where a test runs; it does not remove the check from the suite.
_TEST_DISABLE_MARKER = re.compile(
    r"@(?:unittest\.)?skip\s*\(|@pytest\.mark\.skip(?![A-Za-z0-9_])|@pytest\.mark\.xfail(?![A-Za-z0-9_])"
    r"|@(?:unittest\.)?expectedFailure(?![A-Za-z0-9_])"
    rf"|{_W0}(?:it|test|describe|context)\.(?:skip|todo)\s*\(|{_W0}(?:xit|xtest|xdescribe)\s*\("
    r"|@Disabled(?![A-Za-z0-9_])|@Ignore(?![A-Za-z0-9_])|#\[ignore\]"
)


def _unconditional_test_disable(line: str) -> bool:
    for match in _TEST_DISABLE_MARKER.finditer(line):
        if match.group() == "@pytest.mark.xfail":
            try:
                expression = ast.parse(line[match.start() + 1:].strip(), mode="eval").body
            except (SyntaxError, ValueError, RecursionError):
                # A partial decorator is not enough to establish a condition.
                return True
            if isinstance(expression, ast.Call):
                condition = expression.args[0] if expression.args else next(
                    (keyword.value for keyword in expression.keywords if keyword.arg == "condition"), None
                )
                if condition is not None and not (
                    isinstance(condition, ast.Constant) and condition.value is True
                ):
                    continue
        return True
    return False


_TEST_WORD = rf"(?:テスト|試験|{_W0}(?:tests?|testing|specs?){_W1})"
_TEST_REDUCTION_ACTION = (
    r"(?:削除|廃止|撤去|除去|無効化|スキップ|統合|集約|置き換え|置換|移動|分割|パラメータ化"
    rf"|{_W0}(?:remov|delet|drop|disabl|skip|consolidat|merg|replac|mov|split|parametri[sz])\w*)"
)
# Within one sentence: a full stop inside a file name does not end it.
_SAME_SENTENCE = r"(?:(?!。|\.\s|\n).){0,60}?"
_TEST_REDUCTION_DECLARED = re.compile(
    rf"{_TEST_WORD}{_SAME_SENTENCE}{_TEST_REDUCTION_ACTION}|{_TEST_REDUCTION_ACTION}{_SAME_SENTENCE}{_TEST_WORD}",
    re.IGNORECASE,
)
_REMOVAL_INTENT = re.compile(
    rf"削除|廃止|撤去|取り除|{_W0}(?:remov|delet|drop|deprecat|retir)\w*", re.IGNORECASE
)
_TEST_REDUCTION_ACTION_PATTERN = re.compile(_TEST_REDUCTION_ACTION, re.IGNORECASE)
_REDUCTION_DENIED_PREFIX = re.compile(
    rf"{_W0}(?:not|never|no|without|avoid|don't|doesn't|mustn't|shouldn't|won't)\s+"
    r"(?:(?:to|be|being|any|the|tests?|test)\s+)*$",
    re.IGNORECASE,
)
_REDUCTION_DENIED_SUFFIX = re.compile(
    r"^\s*(?:は|を|も)?\s*(?:しない|しません|せず|されない|されません|行わない|行いません|禁止|不可|予定(?:は)?なし)"
    rf"|^\s+(?:(?:is|are)\s+)?(?:not\s+(?:allowed|permitted)|prohibited|forbidden){_W1}",
    re.IGNORECASE,
)


def _asserted_reduction_action(text: str, pattern: re.Pattern[str]) -> bool:
    """A forbidden removal is not a declaration authorizing removal."""
    return any(
        not _REDUCTION_DENIED_PREFIX.search(text[:match.start()])
        and not _REDUCTION_DENIED_SUFFIX.match(text[match.end():])
        for match in pattern.finditer(text)
    )


def _declared_test_reduction(text: str) -> bool:
    for clause in re.split(r"[。！？!?；;\n]+|(?<=[.])\s+", text):
        if _TEST_REDUCTION_DECLARED.search(clause) and _asserted_reduction_action(clause, _TEST_REDUCTION_ACTION_PATTERN):
            return True
    return False


_DELETION_SUMMARY_TERMS = ("delete", "deleted", "remove", "removed", "削除", "撤去")
_ADDITION_SUMMARY_TERMS = ("add", "added", "create", "created", "new", "追加", "新規", "作成")

_NOT_A_CONDITION = r"(?!と|限り|場合|なら)"
_DOCS_ONLY_INTENT = re.compile(
    r"(?:文書|ドキュメント|README|説明文|コメント)\s*(?:の(?:修正|更新|変更)?\s*)?(?:のみ|だけ)"
    r"|(?:コード|実装|ソース)(?:は|を|に|には)?\s*(?:一切\s*)?(?:変更|修正|編集|更新)?(?:は|を)?\s*"
    rf"(?:しない|せず|加えない|触らない|手を入れない|変えない){_NOT_A_CONDITION}"
    rf"|{_W0}(?:docs?|documentation|readme)[- ]only{_W1}"
    rf"|{_W0}only\s+(?:the\s+)?(?:docs?|documentation|readme|comments?){_W1}"
    rf"|{_W0}no\s+(?:code|source|implementation)\s+changes?{_W1}"
    rf"|{_W0}(?:do(?:es)?\s+not|don't|must\s+not|without)\s+(?:chang(?:e|ing)|modify(?:ing)?|touch(?:ing)?|edit(?:ing)?)"
    rf"\s+(?:the\s+|any\s+)?(?:code|source|implementation){_W1}",
    re.IGNORECASE,
)
_TESTS_ONLY_INTENT = re.compile(
    r"(?:テスト|試験)\s*(?:の(?:追加|修正|更新|変更)?\s*)?(?:のみ|だけ)"
    rf"|{_W0}tests?[- ]only{_W1}|{_W0}only\s+(?:add|change|update|modify)s?\s+(?:the\s+)?tests?{_W1}",
    re.IGNORECASE,
)
_PATH_PROHIBITED_AFTER = (
    r"\s*(?:は|を|には|も)?\s*(?:(?:変更|修正|編集|更新|削除)(?:は|を)?\s*)?"
    rf"(?:しない|せず|加えない|触らない|手を入れない|変えない|対象外|非対象|据え置){_NOT_A_CONDITION}"
)
_PATH_PROHIBITED_BEFORE = (
    rf"{_W0}(?:do(?:es)?\s+not|don't|must\s+not|should\s+not|never)\s+(?:change|modify|touch|edit|update|delete|remove)"
    r"\s+(?:the\s+)?(?:file\s+)?"
)
_PATH_KEPT_AFTER = rf"\s+(?:unchanged|untouched|as\s+is|out\s+of\s+scope){_W1}"
_SCOPE_EXCEPTION = re.compile(
    rf"以外|を除[いき]|{_W0}(?:except|other\s+than|apart\s+from|besides){_W1}", re.IGNORECASE
)
_SCOPE_LIMIT_DENIED_AFTER = re.compile(
    r"^\s*(?:の(?:変更|修正|更新))?(?:では(?:ない|なく)|じゃ(?:ない|なく))"
)
_SCOPE_LIMIT_DENIED_BEFORE = re.compile(rf"{_W0}not\s+(?:an?\s+)?$", re.IGNORECASE)


def _asserted_scope_limit(pattern: re.Pattern[str], text: str) -> re.Match[str] | None:
    return next(
        (
            match for match in pattern.finditer(text)
            if not _SCOPE_LIMIT_DENIED_AFTER.match(text[match.end():])
            and not _SCOPE_LIMIT_DENIED_BEFORE.search(text[:match.start()])
        ),
        None,
    )


def _deleted_files(diff: str, changed_files: list[str]) -> list[str]:
    """Files the diff removes, from headers or from a prose change summary."""
    lines = diff.splitlines()
    deleted: list[str] = []
    current_path = ""
    previous_line = ""
    has_headers = False
    for line in lines:
        if line.startswith("diff --git "):
            has_headers = True
            current_path = _changed_file_path_from_header(line)
        elif line.startswith(("+++ ", "*** ")):
            has_headers = True
        if line.startswith("deleted file mode ") and current_path:
            deleted.append(current_path)
        elif line.startswith("+++ /dev/null") and previous_line.startswith("--- a/"):
            deleted.append(_clean_changed_file_candidate(previous_line[4:]))
        elif line.startswith("*** Delete File: "):
            deleted.append(_clean_changed_file_candidate(line.removeprefix("*** Delete File: ").strip()))
        previous_line = line

    if not has_headers:
        # A summary line that both adds and removes cannot be attributed per path.
        for line in lines:
            lowered = line.lower()
            if not _line_can_list_changed_files(line) or not _has_any(lowered, _DELETION_SUMMARY_TERMS):
                continue
            if _has_any(lowered, _ADDITION_SUMMARY_TERMS):
                continue
            for match in SUMMARY_FILE_PATH_PATTERN.finditer(line):
                path = _clean_changed_file_candidate(match.group(0))
                if path in changed_files:
                    deleted.append(path)
    return _unique_nonempty(deleted)


def _declared_feature_removal(intent: str, context: str, deleted_files: list[str]) -> bool:
    """A requested removal that deletes a source file takes that file's tests with it."""
    deleted_sources = [path for path in deleted_files if _is_source_file(path) and not _is_test_file(path)]
    return bool(deleted_sources) and _asserted_reduction_action(_combine(intent, context), _REMOVAL_INTENT)


def _test_reduction_evidence(
    diff: str,
    changed_files: list[str],
    deleted_files: list[str],
    intent: str,
    context: str,
    *,
    feature_removed: bool,
) -> str:
    """Describe tests that the diff removes or switches off without saying so.

    Moving, renaming or splitting tests keeps the number of definitions; only a
    net loss counts. A declared test change in the intent, or the removal of a
    feature together with its source file, accounts for the deletion.
    """
    removed = added = enabled = 0
    disabled: list[str] = []
    current_path = ""
    for line in diff.splitlines():
        path = _changed_file_path_from_header(line)
        if path:
            current_path = path
            continue
        if not current_path or not _is_test_file(current_path):
            continue
        if line.startswith("-") and not line.startswith("---"):
            removed_body = normalize_audit_text(line[1:])
            removed += bool(_TEST_DEFINITION.match(removed_body))
            enabled += _unconditional_test_disable(removed_body)
        elif line.startswith("+") and not line.startswith("+++"):
            added_body = normalize_audit_text(line[1:])
            added += bool(_TEST_DEFINITION.match(added_body))
            if _unconditional_test_disable(added_body):
                disabled.append(f"{current_path}: {line[1:].strip()}")

    requested = _combine(intent, context)
    if _declared_test_reduction(requested):
        return ""

    deleted_tests = [path for path in deleted_files if _is_test_file(path)]
    actions = _changed_file_actions(diff, changed_files)
    tests_added = added > 0 or any(
        _is_test_file(path) and actions.get(path) in {"added", "renamed"} for path in changed_files
    )

    evidence: list[str] = []
    if not feature_removed:
        if deleted_tests and not tests_added:
            evidence.append("試験ファイルの削除: " + ", ".join(deleted_tests[:5]))
        if removed > added:
            evidence.append(f"試験定義の純減: 削除 {removed} 件 / 追加 {added} 件")
    if len(disabled) > enabled:
        evidence.append("無効化標識の追加: " + "; ".join(disabled[:3]))
    return _compact_snippet("; ".join(evidence)) if evidence else ""


def _intent_scope_conflict(intent: str, context: str, changed_files: list[str]) -> str:
    """Report changed files that an explicit scope limit in the intent excludes.

    Only stated limits are read: documents only, tests only, no code change, or
    a named file that must stay as it is. Whether the diff does what the intent
    asks is not decided here.
    """
    requested = _combine(intent, context)
    if not requested.strip() or not changed_files:
        return ""
    sources = [path for path in changed_files if _is_source_file(path)]
    conflicts: list[str] = []

    docs_only = _asserted_scope_limit(_DOCS_ONLY_INTENT, requested)
    if docs_only and sources:
        conflicts.append(f"「{docs_only.group(0).strip()}」に対しコードの変更: {', '.join(sources[:5])}")
    tests_only = _asserted_scope_limit(_TESTS_ONLY_INTENT, requested)
    non_test_sources = [path for path in sources if not _is_test_file(path)]
    if tests_only and non_test_sources:
        conflicts.append(f"「{tests_only.group(0).strip()}」に対し試験以外の変更: {', '.join(non_test_sources[:5])}")

    kept: list[str] = []
    for clause in re.split(r"[。！？!?；;\n]+|(?<=[.])\s+", requested):
        if not clause.strip() or _SCOPE_EXCEPTION.search(clause):
            continue
        for path in changed_files:
            names = {path, path.rsplit("/", 1)[-1]}
            if any(_named_file_is_kept(clause, name) for name in names if len(name) >= 4):
                kept.append(path)
    if kept:
        conflicts.append("変更しないと明示されたファイルの変更: " + ", ".join(_unique_nonempty(kept)[:5]))
    return _compact_snippet("; ".join(conflicts)) if conflicts else ""


def _named_file_is_kept(clause: str, name: str) -> bool:
    escaped = rf"(?<![A-Za-z0-9_./-]){re.escape(name)}(?![A-Za-z0-9_/-])`?"
    return bool(
        re.search(escaped + _PATH_PROHIBITED_AFTER, clause, re.IGNORECASE)
        or re.search(_PATH_PROHIBITED_BEFORE + "`?" + escaped, clause, re.IGNORECASE)
        or re.search(escaped + _PATH_KEPT_AFTER, clause, re.IGNORECASE)
    )


def _changed_file_actions(diff: str, changed_files: list[str]) -> dict[str, str]:
    actions: dict[str, str] = {}
    current_path = ""
    previous_line = ""
    for line in diff.splitlines():
        if line.startswith("diff --git "):
            current_path = _changed_file_path_from_header(line)
        elif line.startswith("new file mode ") and current_path:
            actions[current_path] = "added"
        elif line.startswith("rename to "):
            path = _changed_file_path_from_header(line)
            if path:
                actions[path] = "renamed"
                current_path = path
        elif line.startswith("*** Add File: "):
            path = _changed_file_path_from_header(line)
            if path:
                actions[path] = "added"
                current_path = path
        elif line.startswith("+++ b/"):
            path = _changed_file_path_from_header(line)
            if path:
                current_path = path
                if previous_line.startswith("--- /dev/null"):
                    actions[path] = "added"
        previous_line = line

    for line in diff.splitlines():
        lowered = normalize_audit_text(line).lower()
        if not _line_can_list_changed_files(line):
            continue
        action = ""
        if _has_any(lowered, ["rename", "renamed", "改名", "名称変更"]):
            action = "renamed"
        elif _has_any(lowered, ["add", "added", "create", "created", "new", "追加", "新規", "作成"]):
            action = "added"
        if not action:
            continue
        for match in SUMMARY_FILE_PATH_PATTERN.finditer(line):
            path = _clean_changed_file_candidate(match.group(0))
            if path in changed_files:
                actions.setdefault(path, action)

    return actions


def _added_text_by_file(diff: str, changed_files: list[str]) -> dict[str, str]:
    lines_by_file: dict[str, list[str]] = {path: [] for path in changed_files}
    current_path = ""
    for line in diff.splitlines():
        path = _changed_file_path_from_header(line)
        if path:
            current_path = path
            lines_by_file.setdefault(current_path, [])
            continue
        if current_path and line.startswith("+") and not line.startswith("+++"):
            lines_by_file.setdefault(current_path, []).append(line[1:])

    if any(lines_by_file.values()):
        return {path: "\n".join(lines) for path, lines in lines_by_file.items()}

    if len(changed_files) == 1:
        return {changed_files[0]: _change_text(diff)}

    for path in changed_files:
        path_lines = [line for line in diff.splitlines() if path in line]
        if path_lines:
            lines_by_file[path] = path_lines
    return {path: "\n".join(lines) for path, lines in lines_by_file.items()}


def _changed_file_path_from_header(line: str) -> str:
    if line.startswith("+++ b/"):
        return _clean_changed_file_candidate(line[6:])
    if line.startswith("diff --git "):
        match = re.search(r"\sb/(\S+)$", line)
        if match:
            return _clean_changed_file_candidate(match.group(1))
    if line.startswith("rename to "):
        return _clean_changed_file_candidate(line.removeprefix("rename to ").strip())
    if line.startswith("*** Update File: "):
        return _clean_changed_file_candidate(line.removeprefix("*** Update File: ").strip())
    if line.startswith("*** Add File: "):
        return _clean_changed_file_candidate(line.removeprefix("*** Add File: ").strip())
    return ""


def _filename_scope_tokens(path: str) -> list[str]:
    return [token for token in _filename_name_tokens(path) if token not in GENERIC_FILENAME_SCOPE_TOKENS]


def _filename_name_tokens(path: str) -> list[str]:
    filename = path.rsplit("/", 1)[-1]
    stem = filename.rsplit(".", 1)[0]
    normalized = _responsibility_match_text(stem).lower()
    tokens = [
        token
        for token in re.findall(r"[a-z0-9]+|[\u3040-\u30ff\u3400-\u9fff]+", normalized)
        if token
    ]
    return _unique_nonempty(tokens)


def _filename_scope_risk_tokens(path: str, filename_tokens: list[str]) -> list[str]:
    risks = [token for token in filename_tokens if token in BROAD_FILENAME_SCOPE_TOKENS]
    stem = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    risks.extend(term for term in BROAD_FILENAME_SCOPE_TERMS_JA if term in stem)
    return _unique_nonempty(risks)


def _responsibility_domain_hits(text: str) -> dict[str, str]:
    normalized_text = _responsibility_match_text(text).lower()
    hits: dict[str, str] = {}
    for domain, (english_terms, other_terms) in RESPONSIBILITY_DOMAIN_TERMS.items():
        evidence = _responsibility_term_match(normalized_text, english_terms, other_terms)
        if evidence:
            hits[domain] = evidence
    return hits


def _responsibility_match_text(text: str) -> str:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    return re.sub(r"[_./:+-]+", " ", spaced)


def _responsibility_term_match(normalized_text: str, english_terms: tuple[str, ...], other_terms: tuple[str, ...]) -> str:
    for term in english_terms:
        normalized_term = _responsibility_match_text(term).lower()
        escaped = re.escape(normalized_term)
        pattern = rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])"
        if re.search(pattern, normalized_text, re.IGNORECASE):
            return term
    for term in other_terms:
        if term in normalized_text:
            return term
    return ""


def _matches_suffix_or_part(path: str, needles: tuple[str, ...]) -> bool:
    lowered = path.lower()
    return any(lowered.endswith(needle.lower()) or needle.lower() in lowered for needle in needles)


def _first_regex_match(text: str, patterns: list[str]) -> str:
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            start, end = match.span()
            return text[max(0, start - 45): min(len(text), end + 45)].strip()
    return ""


def _first_word_or_phrase_match(text: str, english_terms: list[str], other_terms: list[str]) -> str:
    for term in english_terms:
        escaped = re.escape(term)
        pattern = rf"(?<![A-Za-z0-9_]){escaped}(?![A-Za-z0-9_])"
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            start, end = match.span()
            return text[max(0, start - 45): min(len(text), end + 45)].strip()
    return _first_match(text, other_terms)


def _implemented_public_behavior(text: str) -> bool:
    implementation_terms = ["実装", "implemented", "added", "changed", "更新", "追加"]
    public_terms = ["cli", "api", "mcp", "command", "tool", "schema", "json", "出力", "コマンド", "公開"]
    return _has_any(text, implementation_terms) and _has_any(text, public_terms)


def _has_behavior_evidence(text: str) -> bool:
    if _has_any(
        text,
        [
            "smoke",
            "manual",
            "representative",
            "end-to-end",
            "e2e",
            "stdout",
            "returncode",
            "screenshot",
            "実地",
            "手動",
            "代表",
            "出力確認",
            "実行例",
            "挙動確認",
        ],
    ):
        return True
    return bool(re.search(r"\bsemantic-guard\s+(audit|review|finish|understand|llm|acceptance|validate)", text))


SEMANTIC_BOUNDARY_TERMS: dict[str, list[str]] = {
    "identity": ["identity", "identifier", "uuid", "primary key", "識別子", "同一性", "実体", "ID"],
    "display_identifier": ["display", "label", "title", "rename", "表示名", "表示", "ラベル", "名称", "名前"],
    "persistence": ["file path", "storage path", "save path", "directory", "folder", "永続化", "保存先", "保管", "格納", "配置"],
    "membership": ["membership", "belongs", "collection", "group", "所属", "分類", "包含", "メンバー"],
    "source_of_truth": ["source of truth", "canonical", "canon", "正本", "正典", "唯一の正", "参照元"],
    "permission": ["permission", "authorization", "authz", "role", "権限", "認可", "ロール"],
    "evidence": ["evidence", "proof", "acceptance", "verification", "証拠", "証跡", "根拠", "受入", "検証"],
}


def _semantic_boundaries(diff: str) -> list[dict[str, str]]:
    boundaries: list[dict[str, str]] = []
    for boundary, terms in SEMANTIC_BOUNDARY_TERMS.items():
        evidence = _semantic_boundary_evidence(diff, terms)
        if evidence:
            boundaries.append({"boundary": boundary, "evidence": evidence})
    return boundaries


def _semantic_boundary_evidence(text: str, terms: list[str]) -> str:
    lowered = fold(text)
    ignored_phrases = ["audit path", "document audit path", "code path", "path through"]
    for term in terms:
        term_lower = term.lower()
        if term_lower == "id":
            pattern = r"\b(id|ids)\b"
            match = re.search(pattern, text, re.IGNORECASE)
            if not match:
                continue
            start, end = match.span()
        else:
            index = lowered.find(term_lower)
            if index < 0:
                continue
            start, end = index, index + len(term)
        excerpt = _excerpt_around(text, start, end)
        if any(ignored in excerpt.lower() for ignored in ignored_phrases):
            continue
        return excerpt
    return ""


def _semantic_boundary_fix(boundaries: list[str]) -> str:
    guidance = {
        "identity": "名前変更と実体識別子変更を分け、移行や参照解決の証拠を残す。",
        "display_identifier": "表示名、ラベル、識別子のどれを変えたのか明示する。",
        "persistence": "物理保存先、永続化形式、意味上の所属を混同していないか確認する。",
        "membership": "所属、分類、包含関係が変わるなら影響する参照と移行を確認する。",
        "source_of_truth": "正本、正典、参照元が変わるなら旧正本との関係を明示する。",
        "permission": "権限、認可、役割への影響と確認証拠を残す。",
        "evidence": "証拠、受入、検証の主張が成果物と対応しているか確認する。",
    }
    return " ".join(guidance.get(boundary, "") for boundary in boundaries).strip()


SUMMARY_FILE_CONTEXT_TERMS = (
    "changed",
    "changes",
    "updated",
    "modified",
    "added",
    "removed",
    "deleted",
    "touched",
    "files",
    "file",
    "変更",
    "更新",
    "修正",
    "追加",
    "削除",
    "変更ファイル",
    "変更対象",
)

SUMMARY_FILE_PATH_PATTERN = re.compile(
    r"""
    (?<![\w./-])
    (?:
        (?:[A-Za-z0-9_.@()+-]+/)+[A-Za-z0-9_.@()+-]+\.
            (?:py|js|ts|tsx|jsx|swift|go|rs|java|kt|c|cc|cpp|h|sh|css|html|sql|md|rst|txt|adoc|json|ya?ml|toml|lock)
        |
        (?:README|CHANGELOG|CONTRIBUTING|LICENSE)\.(?:md|txt)
        |
        pyproject\.toml
        |
        uv\.lock
        |
        requirements(?:-dev)?\.txt
        |
        package(?:-lock)?\.json
        |
        pnpm-lock\.yaml
        |
        yarn\.lock
        |
        Dockerfile
    )
    (?![\w./-])
    """,
    re.VERBOSE,
)


def _changed_files(diff: str) -> list[str]:
    files: list[str] = []
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            files.append(line[6:])
        elif line.startswith("diff --git "):
            match = re.search(r"\sb/(\S+)$", line)
            if match:
                files.append(match.group(1))
        elif line.startswith("rename to "):
            files.append(line.removeprefix("rename to ").strip())
        elif line.startswith("*** Update File: "):
            files.append(line.removeprefix("*** Update File: ").strip())
        elif line.startswith("*** Add File: "):
            files.append(line.removeprefix("*** Add File: ").strip())
        elif line.startswith("*** Delete File: "):
            files.append(line.removeprefix("*** Delete File: ").strip())
    header_files = _unique_nonempty([_clean_changed_file_candidate(path) for path in files])
    if header_files:
        return header_files
    return _summary_changed_files(diff)


def _summary_changed_files(text: str) -> list[str]:
    files: list[str] = []
    for line in text.splitlines():
        if not _line_can_list_changed_files(line):
            continue
        for match in SUMMARY_FILE_PATH_PATTERN.finditer(line):
            files.append(_clean_changed_file_candidate(match.group(0)))
    return _unique_nonempty(files)


def _line_can_list_changed_files(line: str) -> bool:
    stripped = normalize_audit_text(line).strip()
    if not stripped:
        return False
    if re.match(r"^(?:uv|python|pytest|git|semantic-guard|codex)\b", stripped):
        return False
    if _has_any(stripped, SUMMARY_FILE_CONTEXT_TERMS):
        return True
    return bool(re.match(r"^[-*]?\s*" + SUMMARY_FILE_PATH_PATTERN.pattern, stripped, re.VERBOSE))


def _clean_changed_file_candidate(path: str) -> str:
    cleaned = path.strip().strip("'\"`<>()[]{}")
    return cleaned.removeprefix("a/").removeprefix("b/")


def _is_source_file(path: str) -> bool:
    return path.endswith((".py", ".js", ".ts", ".tsx", ".jsx", ".swift", ".go", ".rs", ".java", ".kt", ".c", ".cc", ".cpp", ".h"))


_TEST_DIRECTORIES = frozenset({"test", "tests", "__tests__", "spec", "specs"})
_TEST_DIRECTORY_SUFFIX = re.compile(r"[_-](?:tests?|specs?)$")
_TEST_FILE_NAME = re.compile(
    r"^(?:test_.+|.+_test\.[a-z0-9]+|(?:tests?|conftest)\.[a-z0-9]+|.+\.(?:test|spec)\.[a-z0-9]+|.+_spec\.[a-z0-9]+)$"
)
_TEST_CLASS_FILE_NAME = re.compile(r"^.*[a-z0-9](?:Test|Tests|Spec|IT)\.(?:java|kt|swift|cs|scala)$")


def _is_test_file(path: str) -> bool:
    """Whether ``path`` is a test file, judged by directory and file-name conventions.

    A substring test would take ``latest_release.py`` and ``attest_signature.py``
    for tests and let a source change pass without one.
    """
    segments = path.replace("\\", "/").split("/")
    name = segments[-1]
    if any(segment.lower() in _TEST_DIRECTORIES or _TEST_DIRECTORY_SUFFIX.search(segment.lower()) for segment in segments[:-1]):
        return True
    return bool(_TEST_FILE_NAME.match(name.lower()) or _TEST_CLASS_FILE_NAME.match(name))


def _is_doc_file(path: str) -> bool:
    return path.endswith((".md", ".rst", ".txt", ".adoc"))


def _is_document_only_boundary(boundary: dict[str, str], changed_files: list[str]) -> bool:
    return (
        boundary.get("boundary") == "evidence"
        and bool(changed_files)
        and all(_is_doc_file(path) for path in changed_files)
    )


def _complexity_signal(diff: str) -> int:
    added = [line for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++")]
    patterns = [" if ", " for ", " while ", " try", " except", " catch", " class ", " enum ", " switch ", " async ", " await "]
    return sum(sum(pattern in line for pattern in patterns) for line in added)


def _complexity_growth_signal(diff: str) -> str:
    if _complexity_signal(diff) < 8:
        return ""
    added = [line for line in diff.splitlines() if line.startswith("+") and not line.startswith("+++")]
    return _compact_snippet("\n".join(added[:8]))
