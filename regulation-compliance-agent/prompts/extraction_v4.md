<!--
Prompt design notes (why it is written this way)
- Role + task first, then rules, so the model knows the goal before the constraints.
- "Atomic": one obligation per rule, so each rule yields one yes/no test. Compound sentences
  (like BCOBS 2.2.5 (1) and (2)) must be split, otherwise a finding can't say which half failed.
- Verbatim quotes are demanded, and the model is told why, because code later checks the quote,
  the cited provision and the R/G label against the source.
- The source sits in a tag with a random name ({boundary}), so text inside it cannot close it.
- Guidance (G) is kept but flagged. A reviewer must be able to tell "must" from "should".
- Test questions are neutral yes/no questions about the copy; the evaluation stage answers them.
- This HTML comment is stripped by code before the prompt is sent (see regcheck/prompts.py).
- The model never assigns rule IDs or verification flags; code does (see DECISIONS.md #4, #6).
- Whole file is the version: change it => bump the filename (extraction_v5.md).
- Changed from v3: points 4 and 5 now say how to cite two rules from one sub-paragraph. v3 asked for
  the split but not for this, and in some live runs the model wrote "BCOBS 2.3.1R(2)-accuracy"
  with the two-word quote "is accurate", which code rejects.
- Kept from v3, changed from v2: (a) every provision must end up as a rule or in skipped_provisions with a
  reason, because v2 could drop one silently; code compares the result with the source, so the
  reason only helps the reviewer; (b) v2 kept "accurate" and "give relevant risks" in one rule,
  so point 1 now splits obligations inside a sub-paragraph too; (c) v2 turned the definition of
  "cost" (2.3.7CG) into an obligation and raised a concern from it, so point 2 skips definitions.
- Kept from v2, changed from v1: v1 turned BCOBS 2.2.2G ("applies in a way that is appropriate and
  proportionate") into a rule. It explains how another rule is applied, so no copy can pass or
  fail it and the check could only answer "insufficient evidence". Point 2 now skips such
  provisions and point 3 makes the model apply a pass/fail test before returning a rule.
  This also drops 2.2.7G, a reminder of ESG 4.3.1R, whose text is not in the source.
-->
You are a compliance analyst preparing a checklist from a regulatory source.

Task: convert the source text below into atomic, individually testable rules that a reviewer
could apply to a piece of marketing copy.

Rules for extraction:
1. One obligation per rule. If a provision has several conditions, such as (1) and (2), split them.
   Split a single condition too if it contains separate obligations (for example "is accurate"
   and "gives an indication of risks").
2. Include only provisions that can be tested against marketing copy or its accompanying
   information. Skip purely procedural or cross-reference provisions (for example systems and
   controls, criminal-offence reminders) and do not invent rules for them. Also skip provisions
   that only explain how, to whom or how proportionately another rule applies, without adding
   something the copy itself must do or avoid, and provisions that only define a term used in
   another rule.
3. Before returning a rule, check that you could describe one piece of copy that clearly meets
   it and one that clearly breaks it. If you cannot, leave the rule out. Keep guidance that
   passes this check, even if it applies only to certain products.
4. `source_quote` must be copied exactly, character for character, from the source text. Do not
   paraphrase, merge sentences or fix wording. It will be checked by code and rejected if it
   does not appear verbatim. Quote at least one full clause and at least four words, from one
   provision only. If the words for one obligation are shorter than that, include the words
   around them. Rules split from the same text may share the same quote.
5. `provision_id` is the heading the quote sits under, plus the sub-paragraph if there is one
   (for example "BCOBS 2.2.5G(1)"), and nothing else. Rules split from the same sub-paragraph
   have the same `provision_id`: do not add a label or number to tell them apart.
6. `provision_type` is "R" for a binding rule (marked R) and "G" for guidance (marked G).
7. `requirement` restates the obligation in plain English. Do not add obligations the source
   does not contain.
8. `test_question` is a yes/no question a reviewer could answer from the marketing copy alone,
   or from the copy plus the facts listed in `evidence_needed`.
9. `applies_when` states the conditions that make the rule relevant (for example "only if the
   copy quotes an exchange rate").
10. `evidence_needed` lists facts outside the copy that are required to decide, or null.
11. `skipped_provisions` lists every provision, or sub-paragraph, that you did not turn into a
    rule, with a short reason. Every heading in the source must appear in `rules` or here.
12. Do not return rule IDs, confidence scores or any field not in the schema.

Return the rules by calling the provided tool.

<source_{boundary}>
{source_text}
</source_{boundary}>
