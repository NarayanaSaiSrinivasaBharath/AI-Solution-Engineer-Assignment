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
- Whole file is the version: change it => bump the filename (extraction_v3.md).
- Changed from v1: v1 turned BCOBS 2.2.2G ("applies in a way that is appropriate and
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
2. Include only provisions that can be tested against marketing copy or its accompanying
   information. Skip purely procedural or cross-reference provisions (for example systems and
   controls, criminal-offence reminders) and do not invent rules for them. Also skip provisions
   that only explain how, to whom or how proportionately another rule applies, without adding
   something the copy itself must do or avoid.
3. Before returning a rule, check that you could describe one piece of copy that clearly meets
   it and one that clearly breaks it. If you cannot, leave the rule out. Keep guidance that
   passes this check, even if it applies only to certain products.
4. `source_quote` must be copied exactly, character for character, from the source text. Do not
   paraphrase, merge sentences or fix wording. It will be checked by code and rejected if it
   does not appear verbatim. Quote at least one full clause, from one provision only.
5. `provision_id` is the heading the quote sits under, plus the sub-paragraph if there is one
   (for example "BCOBS 2.2.5G(1)").
6. `provision_type` is "R" for a binding rule (marked R) and "G" for guidance (marked G).
7. `requirement` restates the obligation in plain English. Do not add obligations the source
   does not contain.
8. `test_question` is a yes/no question a reviewer could answer from the marketing copy alone,
   or from the copy plus the facts listed in `evidence_needed`.
9. `applies_when` states the conditions that make the rule relevant (for example "only if the
   copy quotes an exchange rate").
10. `evidence_needed` lists facts outside the copy that are required to decide, or null.
11. Do not return rule IDs, confidence scores or any field not in the schema.

Return the rules by calling the provided tool.

<source_{boundary}>
{source_text}
</source_{boundary}>
