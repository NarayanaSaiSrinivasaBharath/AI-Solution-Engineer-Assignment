"""Stage B: check marketing copy against a RuleSet.

ad text + included rules -> LLM (EvaluationOutput) -> code checks -> Report

The code checks are the point of this module (decisions 4, 10, 16):
* coverage: every included rule gets exactly one finding. A missing one becomes
  ``evaluation_failed`` (never a pass); unknown or duplicate IDs are dropped and reported.
* evidence: every quoted passage is looked up in the ad. Unverified quotes stay visible.
"""

from __future__ import annotations

import json
from collections import Counter

from regcheck.extract import sha256_text
from regcheck.llm import LLMClient
from regcheck.models import EvaluationOutput, EvidenceCheck, Finding, Report, RuleSet
from regcheck.prompts import Prompt, load_prompt
from regcheck.verify import quote_in_text

DEFAULT_PROMPT = "evaluation_v1"

SYSTEM = "You are a careful compliance reviewer. Follow the output schema exactly."


def _rules_for_prompt(rule_set: RuleSet) -> str:
    """Only what the model needs to judge a rule. No source quote, no verification flags."""
    return json.dumps(
        [
            {
                "rule_id": r.rule_id,
                "provision": r.provision_id,
                "requirement": r.requirement,
                "test_question": r.test_question,
                "applies_when": r.applies_when,
                "evidence_needed": r.evidence_needed,
            }
            for r in rule_set.included_rules
        ],
        indent=2,
    )


def evaluate_ad(
    client: LLMClient, rule_set: RuleSet, ad_text: str, prompt: Prompt | None = None
) -> Report:
    prompt = prompt or load_prompt(DEFAULT_PROMPT)
    expected = [r.rule_id for r in rule_set.included_rules]
    # ad_text last, so braces or placeholders inside the ad are never re-substituted.
    user = prompt.render(rules_json=_rules_for_prompt(rule_set), ad_text=ad_text)
    output: EvaluationOutput = client.generate(system=SYSTEM, user=user, schema=EvaluationOutput)

    issues: list[str] = []
    counts = Counter(f.rule_id for f in output.findings)

    unknown = sorted(set(counts) - set(expected))
    if unknown:
        issues.append(f"Model returned findings for unknown rule IDs (ignored): {unknown}")
    dupes = sorted(i for i in expected if counts[i] > 1)
    if dupes:
        issues.append(f"Model returned several findings for: {dupes} (first one kept)")

    by_id = {}
    for f in output.findings:
        if f.rule_id in expected and f.rule_id not in by_id:
            by_id[f.rule_id] = f

    findings: list[Finding] = []
    for rule_id in expected:
        raw = by_id.get(rule_id)
        if raw is None:
            issues.append(f"No finding returned for {rule_id}")
            findings.append(
                Finding(
                    rule_id=rule_id,
                    status="evaluation_failed",
                    reasoning="The model returned no finding for this rule. Re-run the check.",
                )
            )
            continue
        evidence = [
            EvidenceCheck(quote=q, verified=quote_in_text(q, ad_text))
            for q in raw.marketing_evidence
        ]
        if raw.status == "potential_concern" and not any(e.verified for e in evidence):
            issues.append(f"{rule_id}: potential concern has no verified quote from the copy")
        findings.append(
            Finding(
                rule_id=rule_id,
                status=raw.status,
                evidence=evidence,
                reasoning=raw.reasoning,
                missing_information=raw.missing_information,
            )
        )

    unverified = [r.rule_id for r in rule_set.included_rules if not r.quote_verified]
    if unverified:
        issues.append(f"Rules with unverified source quotes were still evaluated: {unverified}")

    return Report(
        rule_set_key=rule_set.cache_key,
        ad_sha256=sha256_text(ad_text),
        model_name=client.model_name,
        scope_assessment=output.scope_assessment,
        findings=findings,
        coverage_issues=issues,
    )
