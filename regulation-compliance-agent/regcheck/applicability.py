"""Deterministic checks that use what each provision is about.

First, "not applicable", the one status that needs no evidence.

A wrong "not applicable" hides a rule without leaving a trace. Code cannot decide whether a rule
applies, but it can spot answers that do not fit the source or the copy. Those are left for a
person: the finding keeps its status, gets an ``applicability_issue``, and blocks a reassuring
overall result.

Second, the quote behind a "no concern": if the copy has wording the rule is about, the quote must
include it. A real but unrelated passage proves nothing about the rule.

``EXPECTED`` and ``WORDING_TO_QUOTE`` are hand-written for BCOBS 2.2 and 2.3, like ``SOURCE_SCOPE``. Update
them with the source.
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

# More wording a "no concern" has to quote. Not in EXPECTED, because these words can appear in copy
# the rule does not apply to, so "not applicable" stays a fair answer.
WORDING_TO_QUOTE: list[tuple[tuple[str, ...], re.Pattern]] = [
    (("2.2.5A", "2.2.5B"), re.compile(r"\brates?\b", re.I)),
    (("2.3.4",), re.compile(r"\b(?:FCA|PRA|Financial Conduct Authority|Prudential Regulation Authority)\b", re.I)),
    (("2.3.10",), re.compile(r"\b(?:balance|available funds)\b", re.I)),
]


def unquoted_wording(rule: Rule, quotes: list[str], ad_text: str) -> Optional[str]:
    """Wording in the copy that this rule is about and no quote includes, or None.

    None too if the copy has no such wording: then the rule is judged on what is absent.
    """
    number = provision_number(rule.provision_id)
    wordings = [w for provisions, w, _ in EXPECTED if w and number in provisions]
    wordings += [w for provisions, w in WORDING_TO_QUOTE if number in provisions]
    for wording in wordings:
        found = wording.search(ad_text)
        if found and not any(wording.search(quote) for quote in quotes):
            return found.group()
    return None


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
