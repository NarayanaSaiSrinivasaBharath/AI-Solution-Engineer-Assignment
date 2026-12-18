"""The downloadable report: one HTML page that opens in any browser and can be printed."""

from __future__ import annotations

from html import escape
from typing import Optional

from regcheck.assess import next_steps
from regcheck.models import Finding, Report, Rule, RuleSet
from views.common import STATUS_LABEL, STATUS_SHORT, headline, highlight

_STYLE = """
body{font:16px/1.5 system-ui,sans-serif;color:#222;max-width:820px;margin:2rem auto;padding:0 1rem}
.copy{white-space:pre-wrap;border:1px solid #ccc;border-radius:6px;padding:.75rem}
.finding{border-top:1px solid #ddd;padding:.25rem 0;break-inside:avoid}
.notice{border:1px solid #c90;background:#fff8e1;padding:.75rem;border-radius:6px}
td{padding:.15rem 1rem .15rem 0;vertical-align:top;overflow-wrap:anywhere}
"""


def _list(items: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{escape(i)}</li>" for i in items) + "</ul>" if items else ""


def _line(label: str, text: str) -> str:
    return f"<p><strong>{label}:</strong> {escape(text)}</p>"


def _finding(finding: Finding, rule: Optional[Rule]) -> str:
    reference = f"{finding.rule_id} · {rule.provision_id}" if rule else finding.rule_id
    parts = [f"<h4>{escape(reference)}</h4>"]
    if rule:
        kind = "Rule" if rule.provision_type == "R" else "Guidance"
        parts.append(_line(kind, rule.requirement))
    parts.append(_line("Reasoning", finding.reasoning))
    for label, verified in (("Quoted from the ad", True), ("Quoted by the model, but not accepted", False)):
        quotes = [f"“{e.quote}”" + (f" {e.issue}" if e.issue else "") for e in finding.evidence if e.verified == verified]
        if quotes:
            parts.append(f"<p><strong>{label}:</strong></p>{_list(quotes)}")
    if finding.applicability_issue:
        parts.append(_line("Decide whether this rule applies", f"{finding.applicability_issue}."))
    if finding.missing_information:
        parts.append(_line("Missing information", finding.missing_information))
    if rule and finding.status == "not_applicable":
        parts.append(_line("The rule applies when", rule.applies_when))
    if rule:
        parts.append(_line("FCA source text", rule.source_quote))
        if not rule.grounded:
            parts.append(_line("This rule failed source verification", "; ".join(rule.verification_issues)))
    return f"<div class='finding'>{''.join(parts)}</div>"


def build_report_html(report: Report, rule_set: RuleSet, ad_text: str, *, fixture: bool) -> str:
    """Everything from the ad, the model or the source is escaped. No scripts, no remote content."""
    rules = {r.rule_id: r for r in rule_set.rules}
    parts = ["<h1>Marketing copy check</h1>"]
    if fixture:
        parts.append(
            "<p class='notice'><strong>SAMPLE OUTPUT.</strong> No AI model was called. "
            "These findings are hand-written and unrelated to the copy.</p>"
        )
    parts.append(f"<h2>{escape(headline(report, rule_set))}</h2>")
    parts.append(_list(report.overall.reasons))
    parts.append(f"<h3>Suggested next step</h3>{_list(next_steps(report))}")
    if scope := report.scope_assessment:
        parts.append(
            _line("Scope", f"{scope.product_type.rstrip('.')}. Source covers it: {scope.source_covers_product}. {scope.note}")
        )
    for title, issues in (
        ("Technical problems with this run", report.execution_issues),
        ("Quotes or rules that could not be verified", report.grounding_issues),
    ):
        if issues:
            parts.append(f"<h3>{title}</h3>{_list(issues)}")

    quotes = [e.quote for f in report.findings for e in f.evidence if e.verified]
    parts.append(f"<h2>The copy, with quoted evidence highlighted</h2><div class='copy'>{highlight(ad_text, quotes)}</div>")

    parts.append("<h2>Findings</h2>")
    for status in STATUS_SHORT:
        group = [f for f in report.findings if f.status == status]
        if group:
            parts.append(f"<h3>{STATUS_LABEL[status]} ({len(group)})</h3>")
            parts += [_finding(f, rules.get(f.rule_id)) for f in group]

    if rule_set.excluded_rules:
        excluded = [f"{r.rule_id} · {r.provision_id}: {r.requirement}" for r in rule_set.excluded_rules]
        parts.append(f"<h2>Rules excluded by the reviewer, not evaluated</h2>{_list(excluded)}")

    if rule_set.unreviewed_gaps:
        parts.append(f"<h2>Provisions without a rule, not yet reviewed</h2>{_list(rule_set.unreviewed_gaps)}")

    details = {
        "Checked": f"{report.created_at:%Y-%m-%d %H:%M} UTC",
        "Source": "FCA Handbook, BCOBS 2.2 and 2.3 (stored copy)",
        "Model": report.model_name,
        "Prompts": f"{rule_set.prompt_version}, {report.prompt_version}",
        "Rules used": f"{len(report.findings)} of {len(rule_set.rules)}",
        "Fingerprint of the copy (SHA-256)": report.ad_sha256,
        "Fingerprint of the source (SHA-256)": rule_set.source_sha256,
    }
    rows = "".join(f"<tr><td><strong>{escape(k)}</strong></td><td>{escape(v)}</td></tr>" for k, v in details.items())
    parts.append(f"<h2>How this was produced</h2><table>{rows}</table>")
    parts.append("<p>Proof of concept. Not legal advice, and not a compliance clearance or approval.</p>")
    return (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>Marketing copy check</title>"
        f"<style>{_STYLE}</style></head><body>{''.join(parts)}</body></html>"
    )
