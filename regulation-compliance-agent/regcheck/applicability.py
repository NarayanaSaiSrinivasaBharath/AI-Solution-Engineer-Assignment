"""Deterministic checks of "not applicable", the one status that needs no evidence.

A wrong "not applicable" hides a rule without leaving a trace. Code cannot decide whether a rule
applies, but it can spot answers that do not fit the source or the copy. Those are left for a
person: the finding keeps its status, gets an ``applicability_issue``, and blocks a reassuring
overall result.

``EXPECTED`` is hand-written for BCOBS 2.2 and 2.3, like ``SOURCE_SCOPE``. Update it with the source.
"""

from __future__ import annotations

import re
from typing import Optional

from regcheck.models import Finding, Rule
from regcheck.verify import provision_number

# (provisions, wording in the copy that makes them relevant, why they are expected to apply).
# No wording means they apply to all copy the source covers. Where several provisions are listed
# they are alternatives (for example banking or payments), so one of them has to be judged.
EXPECTED: list[tuple[tuple[str, ...], Optional[re.Pattern], str]] = [
    (("2.2.1",), None, "it applies to all copy this source covers"),
    (("2.3.1", "2.3.1A"), None, "either the banking or the payment version applies to all copy this source covers"),
    (("2.3.5",), None, "it applies to all copy this source covers"),
    (
        ("2.2.5",),
        re.compile(r"\b(?:guarant\w+|protect(?:s|ed|ion)?|secur(?:e|es|ed|ely|ity)|safe|risk-free)\b", re.I),
        "the copy uses a term like “guaranteed”, “protected” or “secure”",
    ),
    (("2.2.6",), re.compile(r"\boverdrafts?\b", re.I), "the copy mentions an overdraft"),
    (
        ("2.3.7", "2.3.7A", "2.3.7B"),
        re.compile(r"\b(?:best|better|cheap(?:er|est)|lowest|lower than|compar(?:e|es|ed|ison)|versus|vs|unlike)\b", re.I),
        "the copy seems to make a comparison",
    ),
    (("2.3.8",), re.compile(r"\b(?:interest|AER|tax|tax-free)\b", re.I), "the copy mentions interest or tax"),
]


def unresolved_applicability(findings: list[Finding], rules: list[Rule], ad_text: str) -> dict[str, str]:
    """Rule ID -> why its "not applicable" needs a person to decide. Other findings are left out."""
    numbers = {r.rule_id: provision_number(r.provision_id) for r in rules}
    skipped = {f.rule_id for f in findings if f.status == "not_applicable"}
    issues: dict[str, str] = {}
    for provisions, wording, why in EXPECTED:
        match = wording.search(ad_text) if wording else None
        if wording and not match:
            continue
        ids = {p: [f.rule_id for f in findings if numbers.get(f.rule_id) == p] for p in provisions}
        present = [rule_ids for rule_ids in ids.values() if rule_ids]
        if any(skipped.isdisjoint(rule_ids) for rule_ids in present):
            continue  # one alternative was judged in full
        found = f" (“{match.group()}”)" if match else ""
        issues.update({rule_id: why + found for rule_ids in present for rule_id in rule_ids if rule_id in skipped})
    return issues
