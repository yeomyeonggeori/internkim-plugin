from __future__ import annotations

from dataclasses import replace
import json
import pathlib

from core.office_result import ERROR, WARNING, Issue, IssueKind


DESIGN_RULES_PATH = pathlib.Path(__file__).resolve().parents[2] / "assets" / "design-rules.json"
DESIGN_RULE_DOCUMENT = json.loads(DESIGN_RULES_PATH.read_text(encoding="utf-8"))
DESIGN_RULES = tuple(DESIGN_RULE_DOCUMENT["rules"])
DECK_RULES = tuple(DESIGN_RULE_DOCUMENT["deckRules"])
RULES_BY_CODE = {rule["code"]: rule for rule in DESIGN_RULES + DECK_RULES}


def adapted_rule(rule: dict) -> dict:
    shared = RULES_BY_CODE.get(rule["code"], {})
    return shared | rule | {"threshold": shared.get("threshold", {}) | rule.get("threshold", {})}


PAGE_RULES = tuple(adapted_rule(rule) for rule in DESIGN_RULE_DOCUMENT["pageRules"])


def rule_kind(rule: dict) -> IssueKind:
    return IssueKind(rule["code"], WARNING if rule.get("severity") == WARNING else ERROR, rule["meaning"], rule["suggestion"])


DESIGN_RULE_KINDS = {rule["code"]: rule_kind(rule) for rule in DESIGN_RULES}
DECK_RULE_KINDS = {rule["code"]: rule_kind(rule) for rule in DECK_RULES}
PAGE_RULE_KINDS = {rule["code"]: rule_kind(rule) for rule in PAGE_RULES}
FINDINGS_NAMED_PER_ISSUE = 3


def threshold_of(code: str) -> dict:
    return RULES_BY_CODE[code]["threshold"]


def render_rule_requests(rules: tuple[dict, ...] = DESIGN_RULES, limits: dict[str, object] = {}) -> list[dict]:
    drawn = [rule for rule in rules if "limit" not in rule or rule["limit"] in limits]
    return [{"code": rule["code"], "measure": rule["measure"], "threshold": rule["threshold"] | limit_of(rule, limits), "supersedes": rule.get("supersedes", [])} for rule in drawn]


def limit_of(rule: dict, limits: dict[str, object]) -> dict[str, object]:
    return {"allowed": limits[rule["limit"]]} if "limit" in rule else {}


def deck_rule_requests() -> dict[str, dict]:
    return {rule["measure"]: rule["threshold"] for rule in DECK_RULES}


def render_rule_issues(findings: list[dict], location: str, kinds: dict[str, IssueKind] = DESIGN_RULE_KINDS) -> list[Issue]:
    issues = []
    for code, kind in kinds.items():
        for severity in (ERROR, WARNING):
            found = [finding for finding in findings if finding["code"] == code and finding.get("severity", kind.severity) == severity]
            if found:
                issues.append(replace(kind, severity=severity).issue(f"{kind.meaning}: {named_findings(found)}", location))
    return issues


def named_findings(found: list[dict]) -> str:
    named = "; ".join(named_finding(finding) for finding in found[:FINDINGS_NAMED_PER_ISSUE])
    remainder = len(found) - FINDINGS_NAMED_PER_ISSUE
    return named + (f"; and {remainder} more" if remainder > 0 else "")


def named_finding(finding: dict) -> str:
    text = f' "{finding["text"]}"' if finding.get("text") else ""
    return f"{finding['selector']}{text}, {finding['detail']}"
