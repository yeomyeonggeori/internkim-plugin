from __future__ import annotations

from dataclasses import replace
import json
import pathlib

from core.office_result import ERROR, WARNING, Issue, IssueKind


DESIGN_RULES_PATH = pathlib.Path(__file__).resolve().parents[2] / "assets" / "design-rules.json"
DESIGN_RULE_DOCUMENT = json.loads(DESIGN_RULES_PATH.read_text(encoding="utf-8"))
DESIGN_RULES = tuple(DESIGN_RULE_DOCUMENT["rules"])


def rule_kind(rule: dict) -> IssueKind:
    return IssueKind(rule["code"], WARNING if rule.get("severity") == WARNING else ERROR, rule["meaning"], rule["suggestion"])


DESIGN_RULE_KINDS = {rule["code"]: rule_kind(rule) for rule in DESIGN_RULES}
FINDINGS_NAMED_PER_ISSUE = 3


def render_rule_requests(limits: dict[str, object]) -> list[dict]:
    drawn = [rule for rule in DESIGN_RULES if "limit" not in rule or rule["limit"] in limits]
    return [{"code": rule["code"], "measure": rule["measure"], "threshold": rule["threshold"] | limit_of(rule, limits), "supersedes": rule.get("supersedes", [])} for rule in drawn]


def limit_of(rule: dict, limits: dict[str, object]) -> dict[str, object]:
    return {"allowed": limits[rule["limit"]]} if "limit" in rule else {}


def render_rule_issues(findings: list[dict], location: str) -> list[Issue]:
    issues = []
    for code, kind in DESIGN_RULE_KINDS.items():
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
